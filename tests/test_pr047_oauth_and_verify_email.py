"""Tests for PR #47: Google OAuth hardening and email OTP verification endpoints."""

from types import SimpleNamespace
from unittest.mock import patch

from models import OTPRecord, User, db


def test_google_oauth_verifies_email_issuer_and_disabled_accounts(client, app):
    def _mock_resp(payload):
        return SimpleNamespace(raise_for_status=lambda: None, json=lambda: payload)

    # Unverified Google email rejected
    with patch("requests.get", return_value=_mock_resp({"sub": "g1", "email": "u@gmail.com", "email_verified": "false"})):
        r1 = client.post("/api/auth/google", json={"id_token": "tok"})
    assert r1.status_code == 401
    assert r1.get_json()["code"] == "OAUTH_EMAIL_UNVERIFIED"

    # Untrusted issuer rejected
    with patch(
        "requests.get",
        return_value=_mock_resp({"sub": "g1", "email": "u@gmail.com", "email_verified": "true", "iss": "https://evil.com"}),
    ):
        r2 = client.post("/api/auth/google", json={"id_token": "tok"})
    assert r2.status_code == 401
    assert r2.get_json()["code"] == "OAUTH_INVALID_ISSUER"

    # Valid Google token succeeds
    with patch(
        "requests.get",
        return_value=_mock_resp({
            "sub": "g-123",
            "email": "verified_g@gmail.com",
            "email_verified": "true",
            "iss": "https://accounts.google.com",
            "name": "Google User",
        }),
    ):
        r3 = client.post("/api/auth/google", json={"id_token": "tok"})
    assert r3.status_code == 200
    assert r3.get_json()["token"]

    # Disabled Google user blocked (403)
    with app.app_context():
        u = User.query.filter_by(email="verified_g@gmail.com").first()
        u.is_active = False
        db.session.commit()

    with patch(
        "requests.get",
        return_value=_mock_resp({
            "sub": "g-123",
            "email": "verified_g@gmail.com",
            "email_verified": "true",
            "iss": "https://accounts.google.com",
        }),
    ):
        r4 = client.post("/api/auth/google", json={"id_token": "tok"})
    assert r4.status_code == 403
    assert r4.get_json()["code"] == "ACCOUNT_DISABLED"


def test_email_verification_otp_flow(client, app, auth_headers):
    with app.app_context():
        u = User.query.filter_by(email="citizen@example.com").first()
        u.is_verified = False
        db.session.commit()

    req = client.post("/api/auth/request-verify-email", headers=auth_headers)
    assert req.status_code == 200
    assert "dev_otp" not in req.get_json()

    with app.app_context():
        u = User.query.filter_by(email="citizen@example.com").first()
        otp = OTPRecord.query.filter_by(user_id=u.id, purpose="verify_email", used=False).first().otp_code

    bad = client.post("/api/auth/verify-email", headers=auth_headers, json={"otp": "000000" if otp != "000000" else "999999"})
    assert bad.status_code == 400
    assert bad.get_json()["code"] == "INVALID_OTP"

    ok = client.post("/api/auth/verify-email", headers=auth_headers, json={"otp": otp})
    assert ok.status_code == 200
    assert ok.get_json()["user"]["is_verified"] is True
