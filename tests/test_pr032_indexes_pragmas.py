"""Tests for PR #32: database indexes, Alembic migration, and SQLite PRAGMAs."""

from pathlib import Path

from flask import Flask
from flask_migrate import Migrate, upgrade
from sqlalchemy import inspect, text

from app import create_app
from models import db


def test_alembic_index_migration_creates_expected_indexes(tmp_path):
    db_file = tmp_path / "indexed.db"
    mig_app = Flask("mig_idx_test")
    mig_app.config["SQLALCHEMY_DATABASE_URI"] = f"sqlite:///{db_file}"
    mig_app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
    db.init_app(mig_app)
    Migrate(mig_app, db)

    with mig_app.app_context():
        upgrade(directory="migrations")
        inspector = inspect(db.engine)
        case_idx = {idx["name"] for idx in inspector.get_indexes("cases")}
        doc_idx = {idx["name"] for idx in inspector.get_indexes("documents")}
        notif_idx = {idx["name"] for idx in inspector.get_indexes("notifications")}
        report_idx = {idx["name"] for idx in inspector.get_indexes("reports")}
        kb_idx = {idx["name"] for idx in inspector.get_indexes("knowledge_docs")}
        otp_idx = {idx["name"] for idx in inspector.get_indexes("otp_records")}
        db.engine.dispose()

    assert {"ix_cases_user_id", "ix_cases_case_type", "ix_cases_status"}.issubset(case_idx)
    assert {"ix_documents_user_id", "ix_documents_case_id"}.issubset(doc_idx)
    assert {"ix_notifications_user_id", "ix_notifications_is_read"}.issubset(notif_idx)
    assert {"ix_reports_case_id", "ix_reports_user_id"}.issubset(report_idx)
    assert {"ix_knowledge_docs_domain", "ix_knowledge_docs_jurisdiction", "ix_knowledge_docs_added_by"}.issubset(kb_idx)
    assert {"ix_otp_records_user_id"}.issubset(otp_idx)
    assert len(list(Path("migrations/versions").glob("*.py"))) >= 2


def test_sqlite_pragmas_foreign_keys_and_wal(tmp_path):
    db_file = tmp_path / "pragma_test.db"
    test_app = create_app(
        "testing",
        config_overrides={
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{db_file}",
            "UPLOAD_FOLDER": str(tmp_path / "uploads"),
            "REPORTS_FOLDER": str(tmp_path / "reports"),
        },
    )
    with test_app.app_context():
        fk = db.session.execute(text("PRAGMA foreign_keys")).scalar()
        mode = db.session.execute(text("PRAGMA journal_mode")).scalar()
        db.engine.dispose()

    assert fk == 1
    assert str(mode).lower() == "wal"
