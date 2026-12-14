"""Tests for PR #23: profile management and password change flow."""

from pathlib import Path


def test_update_profile_name(client, auth_headers):
    bad = client.patch("/api/auth/profile", headers=auth_headers, json={"full_name": "   "})
    assert bad.status_code == 400

    ok = client.patch("/api/auth/profile", headers=auth_headers, json={"full_name": "Updated Citizen"})
    assert ok.status_code == 200
    assert ok.get_json()["user"]["full_name"] == "Updated Citizen"

    me = client.get("/api/auth/me", headers=auth_headers)
    assert me.get_json()["user"]["full_name"] == "Updated Citizen"


def test_change_password_flow(client, auth_headers):
    wrong = client.post(
        "/api/auth/change-password",
        headers=auth_headers,
        json={"current_password": "WrongPassword", "new_password": "NewPassword123!"},
    )
    assert wrong.status_code == 401

    short = client.post(
        "/api/auth/change-password",
        headers=auth_headers,
        json={"current_password": "Password123!", "new_password": "short"},
    )
    assert short.status_code == 400

    ok = client.post(
        "/api/auth/change-password",
        headers=auth_headers,
        json={"current_password": "Password123!", "new_password": "NewPassword123!"},
    )
    assert ok.status_code == 200

    login = client.post(
        "/api/auth/login",
        json={"email": "citizen@example.com", "password": "NewPassword123!"},
    )
    assert login.status_code == 200


def test_frontend_profile_stub_replaced():
    js = Path("static/js/auth.js").read_text(encoding="utf-8")
    assert "coming in next version" not in js
    assert "/auth/profile" in js
    assert "/auth/change-password" in js
