"""Tests for PR #93: Docker Compose Production Stack and Nginx Reverse Proxy."""

from pathlib import Path


def test_compose_and_nginx_configuration():
    root = Path(__file__).resolve().parent.parent
    compose = (root / "docker-compose.yml").read_text(encoding="utf-8")

    for expected in (
        "services:",
        "web:",
        "nginx:",
        "service_healthy",
        "jurisai_db:",
        "jurisai_uploads:",
        "jurisai_reports:",
        "/api/health",
    ):
        assert expected in compose

    nginx_conf = (root / "deploy" / "nginx.conf").read_text(encoding="utf-8")
    assert "upstream jurisai_app" in nginx_conf
    assert "client_max_body_size 25m;" in nginx_conf
    assert "proxy_buffering off;" in nginx_conf
    assert "X-Forwarded-For" in nginx_conf
