"""Tests for PR #42: Refresh token issuance, rotation, and logout revocation."""

from auth import decode_token


def test_refresh_token_issuance_rotation_and_replay_protection(client):
    signup = client.post(
        "/api/auth/signup",
        json={
            "email": "refresh@example.com",
            "password": "Password123!",
            "full_name": "Refresh User",
            "role": "citizen",
        },
    )
    assert signup.status_code == 201
    s_data = signup.get_json()
    access1 = s_data["token"]
    refresh1 = s_data["refresh_token"]
    assert decode_token(refresh1)["type"] == "refresh"

    # Access token cannot be passed to /api/auth/refresh
    wrong_type = client.post("/api/auth/refresh", json={"refresh_token": access1})
    assert wrong_type.status_code == 401
    assert wrong_type.get_json()["code"] == "INVALID_TOKEN_TYPE"

    # Refresh succeeds and rotates token pair
    ref_resp = client.post("/api/auth/refresh", json={"refresh_token": refresh1})
    assert ref_resp.status_code == 200
    r_data = ref_resp.get_json()
    access2 = r_data["token"]
    refresh2 = r_data["refresh_token"]
    assert access2 != access1
    assert refresh2 != refresh1

    # Replaying old refresh1 is blocked because it was rotated & revoked
    replay = client.post("/api/auth/refresh", json={"refresh_token": refresh1})
    assert replay.status_code == 401
    assert replay.get_json()["code"] == "TOKEN_REVOKED"

    # Logout revokes both access2 and refresh2
    out = client.post(
        "/api/auth/logout",
        headers={"Authorization": f"Bearer {access2}"},
        json={"refresh_token": refresh2},
    )
    assert out.status_code == 200
    assert client.post("/api/auth/refresh", json={"refresh_token": refresh2}).status_code == 401
