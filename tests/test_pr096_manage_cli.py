"""Tests for PR #96: Operational Management CLI (manage.py)."""

from datetime import datetime, timedelta, timezone
import json
import sqlite3

from manage import main
from models import KnowledgeDoc, OTPRecord, RevokedToken, User, db


def test_manage_cli_commands_end_to_end(app, capsys, tmp_path):
    # 1. seed-kb
    assert main(["seed-kb"], app=app) == 0
    seeded = json.loads(capsys.readouterr().out)
    assert seeded["inserted"] >= 1
    with app.app_context():
        assert KnowledgeDoc.query.count() >= seeded["inserted"]

    # 2. cleanup-tokens (expired removed, active kept)
    with app.app_context():
        user = User.query.first()
        now_naive = datetime.now(timezone.utc).replace(tzinfo=None)
        db.session.add(RevokedToken(jti="expired-jti", expires_at=now_naive - timedelta(hours=1)))
        db.session.add(RevokedToken(jti="active-jti", expires_at=now_naive + timedelta(hours=2)))
        db.session.add(
            OTPRecord(user_id=user.id, otp_code="111111", expires_at=now_naive - timedelta(minutes=5), used=False)
        )
        db.session.commit()

    assert main(["cleanup-tokens"], app=app) == 0
    cleaned = json.loads(capsys.readouterr().out)
    assert cleaned["deleted_revoked_tokens"] == 1
    assert cleaned["deleted_otps"] == 1
    with app.app_context():
        assert RevokedToken.query.filter_by(jti="active-jti").first() is not None

    # 3. backup-db
    backup_file = tmp_path / "backup_copy.db"
    assert main(["backup-db", "--output", str(backup_file)], app=app) == 0
    backup_res = json.loads(capsys.readouterr().out)
    assert backup_file.is_file()
    assert backup_res["bytes"] > 0
    with sqlite3.connect(str(backup_file)) as conn:
        cnt = conn.execute("SELECT COUNT(*) FROM knowledge_docs").fetchone()[0]
        assert cnt >= 1

    # 4. check-config
    assert main(["check-config"], app=app) == 0
    cfg_out = json.loads(capsys.readouterr().out)
    assert cfg_out["secret_key_set"] is True
