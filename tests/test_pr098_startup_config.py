"""Tests for PR #98: Strict Startup Config Validation, .env.example, and Launch Scripts."""

from pathlib import Path
import pytest

import config


def test_validate_runtime_config_enforces_production_invariants():
    class BadProd(config.ProductionConfig):
        SECRET_KEY = "changeme"

    with pytest.raises(RuntimeError):
        config.validate_runtime_config("production", config_cls=BadProd)

    class UnsafeOtpProd(config.ProductionConfig):
        SECRET_KEY = "a" * 40
        EXPOSE_DEV_OTP = True

    with pytest.raises(RuntimeError):
        config.validate_runtime_config("production", config_cls=UnsafeOtpProd)

    class ValidProd(config.ProductionConfig):
        SECRET_KEY = "valid-unique-production-secret-key-at-least-32-chars"
        EXPOSE_DEV_OTP = False
        CORS_ORIGINS = ["https://jurisai.example.org"]

    warnings = config.validate_runtime_config("production", config_cls=ValidProd)
    assert isinstance(warnings, list)


def test_env_example_and_startup_scripts_are_consistent():
    root = Path(__file__).resolve().parent.parent
    env_example = (root / ".env.example").read_text(encoding="utf-8")
    for key in (
        "APP_ENV=",
        "SECRET_KEY=",
        "AI_PROVIDER=",
        "WATSONX_API_KEY=",
        "DATABASE_URL=",
        "CORS_ORIGINS=",
        "RATE_LIMIT_ENABLED=",
    ):
        assert key in env_example

    assert "wsgi.py" in (root / "start.ps1").read_text(encoding="utf-8")
    assert "wsgi.py" in (root / "start.bat").read_text(encoding="utf-8")
    start_sh = (root / "start.sh").read_text(encoding="utf-8")
    assert "gunicorn -c gunicorn.conf.py wsgi:application" in start_sh
