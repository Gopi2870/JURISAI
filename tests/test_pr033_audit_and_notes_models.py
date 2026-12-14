"""Tests for PR #33: AuditLog and CaseNote models and Alembic migration."""

import json

from flask import Flask
from flask_migrate import Migrate, upgrade
from sqlalchemy import inspect

from models import AuditLog, Case, CaseNote, User, db


def test_audit_log_and_case_note_models_crud_and_cascade(app):
    with app.app_context():
        user = User(email="notes_owner@example.com", password_hash="hash", full_name="Notes Owner", role="client")
        db.session.add(user)
        db.session.flush()

        case = Case(user_id=user.id, title="Tenant Dispute", case_type="Civil", status="active")
        db.session.add(case)
        db.session.flush()

        note = CaseNote(
            case_id=case.id,
            user_id=user.id,
            author_role="client",
            content="Landlord sent eviction notice on Monday.",
            is_internal=False,
        )
        audit = AuditLog(
            user_id=user.id,
            action="case.created",
            resource_type="case",
            resource_id=case.id,
            ip_address="127.0.0.1",
            details=json.dumps({"case_type": "Civil"}),
        )
        db.session.add_all([note, audit])
        db.session.commit()

        note_dict = note.to_dict()
        assert note_dict["case_id"] == case.id
        assert note_dict["is_internal"] is False
        assert "Monday" in note_dict["content"]

        audit_dict = audit.to_dict()
        assert audit_dict["action"] == "case.created"
        assert audit_dict["details"] == {"case_type": "Civil"}
        assert audit_dict["ip_address"] == "127.0.0.1"

        # Invalid JSON details fallback preserves string
        bad_audit = AuditLog(action="auth.failed", details="raw-text")
        assert bad_audit.to_dict()["details"] == "raw-text"

        # Cascade deletion when Case is deleted
        db.session.delete(case)
        db.session.commit()
        assert CaseNote.query.filter_by(case_id=case.id).count() == 0


def test_alembic_migration_adds_audit_and_note_tables(tmp_path):
    db_file = tmp_path / "mig33_test.db"
    mig_app = Flask("mig33_test")
    mig_app.config["SQLALCHEMY_DATABASE_URI"] = f"sqlite:///{db_file}"
    mig_app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
    db.init_app(mig_app)
    Migrate(mig_app, db)

    with mig_app.app_context():
        upgrade(directory="migrations")
        inspector = inspect(db.engine)
        tables = set(inspector.get_table_names())
        note_cols = {c["name"] for c in inspector.get_columns("case_notes")}
        audit_cols = {c["name"] for c in inspector.get_columns("audit_logs")}
        db.engine.dispose()

    assert {"case_notes", "audit_logs"}.issubset(tables)
    assert {"id", "case_id", "user_id", "author_role", "content", "is_internal"}.issubset(note_cols)
    assert {"id", "user_id", "action", "resource_type", "resource_id", "ip_address", "details"}.issubset(audit_cols)
