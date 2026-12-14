"""Tests for PR #43: Account lockout after failed logins and OTP attempt limits."""

from auth import generate_otp, verify_otp
from models import User


def test_account_lockout_after_failed_logins(client, app):
    # Create user
    client.post(
        "/api/auth/signup",
        json={
            "email": "lockout@example.com",
            "password": "Password123!",
            "full_name": "Lockout User",
            "role": "citizen",
        },
    )

    # 5 consecutive failed logins trigger lockout
    for _ in range(5):
        r = client.post("/api/auth/login", json={"email": "lockout@example.com", "password": "WrongPassword!"})
        assert r.status_code == 401

    # 6th attempt even with valid password returns 423 ACCOUNT_LOCKED
    locked = client.post("/api/auth/login", json={"email": "lockout@example.com", "password": "Password123!"})
    assert locked.status_code == 423
    assert locked.get_json()["code"] == "ACCOUNT_LOCKED"


def test_otp_invalidated_after_max_wrong_attempts(client, app):
    client.post(
        "/api/auth/signup",
        json={
            "email": "otplimit@example.com",
            "password": "Password123!",
            "full_name": "OTP Limit User",
            "role": "citizen",
        },
    )
    with app.app_context():
        user = User.query.filter_by(email="otplimit@example.com").first()
        real_code = generate_otp(user.id, "password_reset")

        for _ in range(5):
            assert verify_otp(user.id, "000000" if real_code != "000000" else "999999", "password_reset") is False

        # Even the real OTP is now burned and rejected
        assert verify_otp(user.id, real_code, "password_reset") is False
