"""Tests for PR #100: v1.0.0 Production Release Readiness Smoke Suite."""

from pathlib import Path


def test_release_version_changelog_and_endpoints(client):
    root = Path(__file__).resolve().parent.parent
    version = (root / "VERSION").read_text(encoding="utf-8").strip()
    assert version == "1.0.0"

    changelog = (root / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "[1.0.0]" in changelog
    for phase_num in range(1, 11):
        assert f"Phase {phase_num} " in changelog

    health = client.get("/api/health")
    assert health.status_code == 200
    body = health.get_json()
    assert body["status"] == "ok"
    assert body["version"] == "1.0.0"

    assert client.get("/api/health/live").status_code == 200
    assert client.get("/api/health/ready").status_code == 200
    assert client.get("/api/metrics").status_code == 200
    assert client.get("/api/openapi.json").status_code == 200
