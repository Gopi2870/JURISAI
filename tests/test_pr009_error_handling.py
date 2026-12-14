"""Tests for PR #9: safe JSON body parsing and centralized JSON error handlers."""

from unittest.mock import patch

from watsonx_client import WatsonXRequestError


def test_malformed_json_returns_clean_400_json(client):
    resp = client.post(
        "/api/auth/login",
        data="{invalid-json",
        content_type="application/json",
    )
    assert resp.status_code == 400
    assert resp.is_json
    assert resp.get_json()["error"] == "Invalid JSON body"


def test_non_object_json_returns_400_json(client, auth_headers):
    resp = client.post(
        "/api/cases",
        headers=auth_headers,
        json=["not", "an", "object"],
    )
    assert resp.status_code == 400
    assert resp.is_json
    assert resp.get_json()["error"] == "JSON object expected"


def test_api_404_returns_json_not_html(client, auth_headers):
    resp = client.get("/api/cases/non-existent-id", headers=auth_headers)
    assert resp.status_code == 404
    assert resp.is_json
    assert "error" in resp.get_json()


def test_case_chat_does_not_leak_internal_exception_details(client, auth_headers):
    c = client.post(
        "/api/cases",
        headers=auth_headers,
        json={"title": "Chat Safety Test", "case_type": "consumer"},
    )
    case_id = c.get_json()["case"]["id"]

    with patch("watsonx_client.chat", side_effect=WatsonXRequestError("secret-internal-token-123")):
        r1 = client.post(
            f"/api/cases/{case_id}/chat",
            headers=auth_headers,
            json={"message": "Hello"},
        )
    assert r1.status_code == 502
    assert "secret-internal-token-123" not in r1.get_json()["error"]

    with patch("watsonx_client.chat", side_effect=RuntimeError("db-password-leak")):
        r2 = client.post(
            f"/api/cases/{case_id}/chat",
            headers=auth_headers,
            json={"message": "Hello"},
        )
    assert r2.status_code == 500
    assert r2.get_json()["error"] == "Internal server error"
