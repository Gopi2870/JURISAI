"""Tests for PR #92: Multi-Stage Non-Root Dockerfile and .dockerignore."""

from pathlib import Path


def test_dockerfile_multi_stage_non_root_and_healthcheck():
    root = Path(__file__).resolve().parent.parent
    dockerfile = (root / "Dockerfile").read_text(encoding="utf-8")

    assert "AS builder" in dockerfile
    assert "AS runtime" in dockerfile
    assert "USER jurisai" in dockerfile
    assert "HEALTHCHECK" in dockerfile
    assert "/api/health" in dockerfile
    assert '"gunicorn", "-c", "gunicorn.conf.py", "wsgi:application"' in dockerfile

    dockerignore = (root / ".dockerignore").read_text(encoding="utf-8")
    for pattern in (".git", ".env", "__pycache__", "tests", "*.db"):
        assert pattern in dockerignore
