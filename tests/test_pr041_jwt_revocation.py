"""Tests for PR #41: JWT claims (jti/iss/aud), logout revocation blocklist, and prod SECRET_KEY validation."""

import pytest

from auth import JWT_AUDIENCE, JWT_ISSUER, decode_token
from config import ProductionConfig


def test_jwt_claims_and_logout_revocation(client, auth_headers):
    token = auth_headers["Authorization"].split(" ", 1)[1]
    payload = decode_token(token)
    assert payload["iss"] == JWT_ISSUER
    assert payload["aud"] == JWT_AUDIENCE
    assert payload["jti"]
    assert payload["type"] == "access"

    # Authenticated request succeeds before logout
    assert client.get("/api/auth/me", headers=auth_headers).status_code == 200

    # Logout revokes current token JTI
    logout_resp = client.post("/api/auth/logout", headers=auth_headers)
    assert logout_resp.status_code == 200

    # Reusing the same token after logout is rejected with TOKEN_REVOKED
    me_after = client.get("/api/auth/me", headers=auth_headers)
    assert me_after.status_code == 401
    assert me_after.get_json()["code"] == "TOKEN_REVOKED"


def test_production_secret_key_validation():
    for bad in ("", "changeme", "short-key"):
        with pytest.raises(RuntimeError):
            ProductionConfig.validate_security(bad)
    ProductionConfig.validate_security("a" * 32)
