"""Tests for PR #82: Auth, Token Claims, Lockout, and RBAC Authorization Matrix."""

import json
import jwt as pyjwt

import config
from auth import JWT_AUDIENCE, JWT_ISSUER, create_token_pair


def _register_and_login(client, email: str, role: str = "citizen", password: str = "StrongPass123!"):
    reg = client.post(
        "/api/auth/signup",
        data=json.dumps({"email": email, "password": password, "full_name": "Test User", "role": role}),
        content_type="application/json",
    )
    if reg.status_code == 201:
        return reg.get_json()["token"]
    login = client.post(
        "/api/auth/login",
        data=json.dumps({"email": email, "password": password}),
        content_type="application/json",
    )
    return login.get_json()["token"]


def test_rbac_matrix_across_roles(client, auth_headers, admin_headers):
    lawyer_token = _register_and_login(client, "lawyer_matrix@example.com", role="lawyer")
    lawyer_headers = {"Authorization": f"Bearer {lawyer_token}"}

    # Public signup cannot self-assign admin
    forged_signup = client.post(
        "/api/auth/signup",
        data=json.dumps({
            "email": "evil_admin@example.com",
            "password": "Password123!",
            "full_name": "Evil Admin",
            "role": "admin",
        }),
        content_type="application/json",
    )
    assert forged_signup.status_code in (400, 403)

    # Admin-only endpoints matrix
    for path in ("/api/admin/analytics", "/api/admin/users", "/api/admin/audit-logs"):
        assert client.get(path).status_code == 401
        assert client.get(path, headers=auth_headers).status_code == 403
        assert client.get(path, headers=lawyer_headers).status_code == 403
        assert client.get(path, headers=admin_headers).status_code == 200

    # Lawyer + Admin endpoints matrix
    assert client.get("/api/lawyer/cases").status_code == 401
    assert client.get("/api/lawyer/cases", headers=auth_headers).status_code == 403
    assert client.get("/api/lawyer/cases", headers=lawyer_headers).status_code == 200
    assert client.get("/api/lawyer/cases", headers=admin_headers).status_code == 200


def test_token_claims_refresh_rejection_and_logout_revocation(client):
    token = _register_and_login(client, "claims_user@example.com", role="citizen")
    assert token

    _, refresh_tok = create_token_pair("user-1", "citizen")
    # Refresh token must NOT be accepted as an access bearer token
    refresh_as_bearer = {"Authorization": f"Bearer {refresh_tok}"}
    assert client.get("/api/auth/me", headers=refresh_as_bearer).status_code == 401

    # Wrong issuer / audience rejected
    bad_iss = pyjwt.encode(
        {"sub": "user-1", "type": "access", "iss": "other-issuer", "aud": JWT_AUDIENCE},
        config.SECRET_KEY,
        algorithm="HS256",
    )
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {bad_iss}"}).status_code == 401

    bad_aud = pyjwt.encode(
        {"sub": "user-1", "type": "access", "iss": JWT_ISSUER, "aud": "wrong-aud"},
        config.SECRET_KEY,
        algorithm="HS256",
    )
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {bad_aud}"}).status_code == 401

    # Access token works before logout and fails after logout revocation
    headers = {"Authorization": f"Bearer {token}"}
    assert client.get("/api/auth/me", headers=headers).status_code == 200
    assert client.post("/api/auth/logout", headers=headers, data=json.dumps({}), content_type="application/json").status_code == 200
    assert client.get("/api/auth/me", headers=headers).status_code == 401
