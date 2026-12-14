"""Tests for PR #44: Sliding-window API rate limiter and HTTP 429 headers."""

from app import create_app
from services.rate_limiter import SlidingWindowRateLimiter


def test_sliding_window_limiter_expiration():
    now = [100.0]
    limiter = SlidingWindowRateLimiter(time_fn=lambda: now[0])

    ok1, rem1, _ = limiter.check("ip1", limit=2, window_seconds=10)
    ok2, rem2, _ = limiter.check("ip1", limit=2, window_seconds=10)
    ok3, rem3, reset3 = limiter.check("ip1", limit=2, window_seconds=10)

    assert (ok1, rem1) == (True, 1)
    assert (ok2, rem2) == (True, 0)
    assert (ok3, rem3) == (False, 0)
    assert reset3 >= 1

    # Advance past window and confirm capacity resets
    now[0] += 11.0
    ok4, rem4, _ = limiter.check("ip1", limit=2, window_seconds=10)
    assert (ok4, rem4) == (True, 1)


def test_http_rate_limit_enforcement_and_headers(tmp_path):
    limited_app = create_app(
        "testing",
        config_overrides={
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{tmp_path / 'rl.db'}",
            "UPLOAD_FOLDER": str(tmp_path / "u"),
            "REPORTS_FOLDER": str(tmp_path / "r"),
            "RATE_LIMIT_ENABLED": True,
            "RATE_LIMIT_AUTH_PER_MIN": 2,
        },
    )
    client = limited_app.test_client()

    r1 = client.post("/api/auth/login", json={"email": "x@example.com", "password": "pw"})
    assert r1.status_code == 401
    assert r1.headers.get("X-RateLimit-Limit") == "2"
    assert r1.headers.get("X-RateLimit-Remaining") == "1"

    r2 = client.post("/api/auth/login", json={"email": "x@example.com", "password": "pw"})
    assert r2.status_code == 401
    assert r2.headers.get("X-RateLimit-Remaining") == "0"

    r3 = client.post("/api/auth/login", json={"email": "x@example.com", "password": "pw"})
    assert r3.status_code == 429
    assert r3.get_json()["code"] == "RATE_LIMIT_EXCEEDED"
    assert int(r3.headers.get("Retry-After", "0")) >= 1
