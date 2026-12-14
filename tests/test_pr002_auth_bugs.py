"""Tests for PR #2: auth privilege escalation, User.to_dict, and OTP exposure fixes."""

from models import OTPRecord, User


def test_signup_blocks_admin_self_registration(client):
    resp = client.post(
        "/api/auth/signup",
        json={
            "email": "attacker@example.com",
            "password": "Password123!",
            "full_name": "Attacker",
            "role": "admin",
        },
    )
    assert resp.status_code == 403
    assert "admin" in resp.get_json()["error"].lower()


def test_signup_rejects_unknown_role(client):
    resp = client.post(
        "/api/auth/signup",
        json={
            "email": "bob@example.com",
            "password": "Password123!",
            "full_name": "Bob",
            "role": "superuser",
        },
    )
    assert resp.status_code == 400


def test_signup_allows_citizen_and_lawyer(client):
    r1 = client.post(
        "/api/auth/signup",
        json={"email": "c@example.com", "password": "Password123!", "full_name": "C", "role": "citizen"},
    )
    assert r1.status_code == 201
    assert r1.get_json()["user"]["role"] == "citizen"

    r2 = client.post(
        "/api/auth/signup",
        json={"email": "l@example.com", "password": "Password123!", "full_name": "L", "role": "lawyer"},
    )
    assert r2.status_code == 201
    assert r2.get_json()["user"]["role"] == "lawyer"


def test_user_to_dict_includes_is_active(client, admin_headers, user_token):
    resp = client.get("/api/admin/users", headers=admin_headers)
    assert resp.status_code == 200
    users = resp.get_json()["users"]
    assert len(users) >= 2
    for u in users:
        assert "is_active" in u
        assert u["is_active"] is True


def test_forgot_password_hides_otp_by_default_and_resets_by_email(app, client):
    client.post(
        "/api/auth/signup",
        json={"email": "reset@example.com", "password": "OldPassword123!", "full_name": "Reset User"},
    )
    resp = client.post("/api/auth/forgot-password", json={"email": "reset@example.com"})
    assert resp.status_code == 200
    body = resp.get_json()
    assert "otp" not in body
    assert "user_id" not in body

    with app.app_context():
        user = User.query.filter_by(email="reset@example.com").first()
        otp_rec = OTPRecord.query.filter_by(user_id=user.id, used=False).first()
        assert otp_rec is not None
        code = otp_rec.otp_code

    reset_resp = client.post(
        "/api/auth/reset-password",
        json={"email": "reset@example.com", "otp": code, "new_password": "NewPassword123!"},
    )
    assert reset_resp.status_code == 200

    login_resp = client.post(
        "/api/auth/login",
        json={"email": "reset@example.com", "password": "NewPassword123!"},
    )
    assert login_resp.status_code == 200


def test_forgot_password_exposes_otp_only_when_configured(app, client):
    client.post(
        "/api/auth/signup",
        json={"email": "dev@example.com", "password": "Password123!", "full_name": "Dev User"},
    )
    app.config["EXPOSE_DEV_OTP"] = True
    resp = client.post("/api/auth/forgot-password", json={"email": "dev@example.com"})
    assert resp.status_code == 200
    body = resp.get_json()
    assert "otp" in body
    assert len(body["otp"]) == 6
    assert "user_id" in body
