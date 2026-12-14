"""Tests for PR #45: OWASP HTTP security headers, CSP, HSTS, and CORS origins."""

from app import create_app


def test_security_headers_present_on_responses(client):
    resp = client.get("/api/health")
    assert resp.status_code == 200
    assert resp.headers.get("X-Content-Type-Options") == "nosniff"
    assert resp.headers.get("X-Frame-Options") == "DENY"
    assert resp.headers.get("Referrer-Policy") == "strict-origin-when-cross-origin"
    assert "camera=()" in resp.headers.get("Permissions-Policy", "")
    csp = resp.headers.get("Content-Security-Policy", "")
    assert "object-src 'none'" in csp
    assert "frame-ancestors 'none'" in csp

    docs_resp = client.get("/api/docs")
    assert docs_resp.status_code == 200
    assert "https://unpkg.com" in docs_resp.headers.get("Content-Security-Policy", "")


def test_hsts_and_restricted_cors_origins(tmp_path):
    sec_app = create_app(
        "testing",
        config_overrides={
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{tmp_path / 'sec.db'}",
            "UPLOAD_FOLDER": str(tmp_path / "u"),
            "REPORTS_FOLDER": str(tmp_path / "r"),
            "ENABLE_HSTS": True,
            "CORS_ORIGINS": ["https://jurisai.example.com"],
        },
    )
    c = sec_app.test_client()
    r = c.get("/api/health", headers={"Origin": "https://jurisai.example.com"})
    assert "max-age=31536000" in r.headers.get("Strict-Transport-Security", "")
    assert r.headers.get("Access-Control-Allow-Origin") == "https://jurisai.example.com"

    disallowed = c.get("/api/health", headers={"Origin": "https://evil.example.net"})
    assert disallowed.headers.get("Access-Control-Allow-Origin") is None
