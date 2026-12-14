"""Tests for PR #50: OWASP Top 10 regression & security posture verification suite."""

import base64
import json
import jwt
import pytest

from logging_config import sanitize_request_id
from services.storage_service import StorageError, resolve_safe_path


def test_owasp_a01_broken_access_control_and_idor(client, auth_headers):
    # Citizen creates a private case
    c_resp = client.post(
        "/api/cases",
        headers=auth_headers,
        json={"title": "Confidential Case", "case_type": "family"},
    )
    assert c_resp.status_code == 201
    case_id = c_resp.get_json()["case"]["id"]

    # Register a second citizen and a lawyer
    r2 = client.post(
        "/api/auth/signup",
        json={"email": "other@example.com", "password": "Password123!", "full_name": "Other User", "role": "citizen"},
    )
    h2 = {"Authorization": f"Bearer {r2.get_json()['token']}"}

    r_law = client.post(
        "/api/auth/signup",
        json={"email": "counsel@example.com", "password": "Password123!", "full_name": "Lawyer User", "role": "lawyer"},
    )
    h_law = {"Authorization": f"Bearer {r_law.get_json()['token']}"}

    # Cross-tenant IDOR reads/writes/exports return 404
    for method, url in (
        ("GET", f"/api/cases/{case_id}"),
        ("PATCH", f"/api/cases/{case_id}"),
        ("DELETE", f"/api/cases/{case_id}"),
        ("GET", f"/api/cases/{case_id}/export?format=json"),
        ("GET", f"/api/cases/{case_id}/notes"),
    ):
        resp = client.open(url, method=method, headers=h2, json={"title": "Tampered"} if method == "PATCH" else None)
        assert resp.status_code == 404

    # Non-admin (citizen & lawyer) blocked from all admin endpoints
    for hdrs in (auth_headers, h_law):
        for admin_path in ("/api/admin/users", "/api/admin/analytics", "/api/admin/audit-logs"):
            assert client.get(admin_path, headers=hdrs).status_code == 403


def test_owasp_a02_jwt_forgery_and_sensitive_data_exposure(client, auth_headers):
    # Unsecured alg=none JWT token must be rejected
    hdr_b64 = base64.urlsafe_b64encode(json.dumps({"alg": "none", "typ": "JWT"}).encode()).rstrip(b"=").decode()
    pay_b64 = base64.urlsafe_b64encode(json.dumps({"sub": "fake", "role": "admin"}).encode()).rstrip(b"=").decode()
    none_tok = f"{hdr_b64}.{pay_b64}."
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {none_tok}"}).status_code == 401

    # Wrong signing secret rejected
    forged = jwt.encode({"sub": "fake", "role": "admin"}, "wrong-secret-key-at-least-32-chars!!", algorithm="HS256")
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {forged}"}).status_code == 401

    # /api/auth/me must never leak password_hash or locked metadata
    me = client.get("/api/auth/me", headers=auth_headers).get_json()["user"]
    assert "password_hash" not in me


def test_owasp_a03_injection_and_path_traversal(client, auth_headers, tmp_path):
    # SQL injection search string must not raise 500 or leak foreign records
    sqli = "' OR 1=1; DROP TABLE users; --"
    assert client.get(f"/api/cases?q={sqli}", headers=auth_headers).status_code == 200
    assert client.get(f"/api/knowledge?q={sqli}", headers=auth_headers).status_code == 200

    # CRLF and non-token characters in X-Request-ID are sanitized cleanly
    sanitized_crlf = sanitize_request_id("abc\r\nSet-Cookie: evil=1")
    assert "\r" not in sanitized_crlf and "\n" not in sanitized_crlf
    resp = client.get("/api/health", headers={"X-Request-ID": "bad header <script>"})
    assert "<script>" not in resp.headers.get("X-Request-ID", "")

    # Path traversal blocked in storage helper
    for evil_name in ("../secret.txt", "/etc/passwd", "a/b.txt", "bad\x00.txt"):
        with pytest.raises(StorageError):
            resolve_safe_path(str(tmp_path), evil_name)
