"""Tests for PR #31: Flask-Migrate and Alembic initial schema migration."""

from pathlib import Path
from flask import Flask
from flask_migrate import Migrate, upgrade
from sqlalchemy import inspect

from models import db


def test_alembic_initial_migration_applies_cleanly(tmp_path):
    assert Path("migrations/alembic.ini").exists()
    assert Path("migrations/env.py").exists()
    revisions = list(Path("migrations/versions").glob("*.py"))
    assert len(revisions) >= 1

    db_file = tmp_path / "migrated.db"
    mig_app = Flask("mig_test")
    mig_app.config["SQLALCHEMY_DATABASE_URI"] = f"sqlite:///{db_file}"
    mig_app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
    db.init_app(mig_app)
    Migrate(mig_app, db)

    with mig_app.app_context():
        upgrade(directory="migrations")
        tables = set(inspect(db.engine).get_table_names())
        db.engine.dispose()

    expected = {"users", "otp_records", "cases", "documents", "reports", "notifications", "knowledge_docs", "alembic_version"}
    assert expected.issubset(tables)
