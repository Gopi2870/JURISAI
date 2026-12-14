"""Tests for PR #11: environment-specific Config classes and create_app factory."""

import config
from app import create_app


def test_get_config_resolves_environments():
    assert config.get_config("development") is config.DevelopmentConfig
    assert config.get_config("dev") is config.DevelopmentConfig
    assert config.get_config("testing") is config.TestingConfig
    assert config.get_config("test") is config.TestingConfig
    assert config.get_config("production") is config.ProductionConfig
    assert config.get_config("unknown-env") is config.ProductionConfig


def test_create_app_supports_config_name_and_overrides(tmp_path):
    db_file = tmp_path / "custom.db"
    up_dir = tmp_path / "up"
    rep_dir = tmp_path / "rep"

    app = create_app(
        "testing",
        config_overrides={
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{db_file}",
            "UPLOAD_FOLDER": str(up_dir),
            "REPORTS_FOLDER": str(rep_dir),
            "EXPOSE_DEV_OTP": True,
        },
    )
    assert app.config["TESTING"] is True
    assert app.config["EXPOSE_DEV_OTP"] is True
    assert up_dir.exists()
    assert rep_dir.exists()
