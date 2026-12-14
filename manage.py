"""Operational management CLI for JURISAI (seed-kb, cleanup-tokens, backup-db, check-config)."""

import argparse
from datetime import datetime, timezone
import json
import os
import sqlite3
import sys

import config
from models import OTPRecord, RevokedToken, db
from services.kb_seeder import seed_knowledge_base


def cmd_seed_kb(app) -> dict:
    """Seed curated legal statutes and guides into the Knowledge Base."""
    with app.app_context():
        return seed_knowledge_base()


def cmd_cleanup_tokens(app) -> dict:
    """Purge expired RevokedToken and expired/used OTPRecord rows."""
    now_naive = datetime.now(timezone.utc).replace(tzinfo=None)
    with app.app_context():
        deleted_tokens = RevokedToken.query.filter(RevokedToken.expires_at < now_naive).delete()
        deleted_otps = OTPRecord.query.filter(
            (OTPRecord.expires_at < now_naive) | (OTPRecord.used.is_(True))
        ).delete(synchronize_session=False)
        db.session.commit()
        return {"deleted_revoked_tokens": int(deleted_tokens), "deleted_otps": int(deleted_otps)}


def cmd_backup_db(app, output_path: str | None = None) -> dict:
    """Create a consistent online backup of a SQLite database using sqlite3.backup()."""
    with app.app_context():
        uri = str(app.config.get("SQLALCHEMY_DATABASE_URI", ""))
    if not uri.startswith("sqlite:///"):
        raise ValueError("backup-db only supports file-backed sqlite:/// databases")

    src_path = uri[len("sqlite:///"):]
    if not os.path.exists(src_path):
        raise FileNotFoundError(f"Source database does not exist: {src_path}")

    if not output_path:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        os.makedirs("backups", exist_ok=True)
        output_path = os.path.join("backups", f"legal_aid_{stamp}.db")
    else:
        parent = os.path.dirname(os.path.abspath(output_path))
        if parent:
            os.makedirs(parent, exist_ok=True)

    with sqlite3.connect(src_path) as src_conn, sqlite3.connect(output_path) as dst_conn:
        src_conn.backup(dst_conn)

    return {"source": src_path, "backup": output_path, "bytes": os.path.getsize(output_path)}


def cmd_check_config(app) -> dict:
    """Validate critical configuration flags without printing sensitive secret values."""
    with app.app_context():
        db_uri = str(app.config.get("SQLALCHEMY_DATABASE_URI", ""))
        safe_db = db_uri.split("@")[-1] if "@" in db_uri else db_uri
        return {
            "env": os.getenv("FLASK_ENV", "development"),
            "ai_provider": getattr(config, "AI_PROVIDER", "watsonx"),
            "database": safe_db,
            "secret_key_set": bool(app.config.get("SECRET_KEY")),
            "rate_limit_enabled": bool(app.config.get("RATE_LIMIT_ENABLED", True)),
        }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="manage.py", description="JURISAI operational management CLI")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("seed-kb", help="Seed default legal statutes into Knowledge Base")
    sub.add_parser("cleanup-tokens", help="Delete expired revoked JWTs and OTP records")
    backup_p = sub.add_parser("backup-db", help="Create a consistent SQLite database backup")
    backup_p.add_argument("--output", "-o", default=None, help="Destination backup file path")
    sub.add_parser("check-config", help="Validate and inspect sanitized runtime config")
    return parser


def main(argv: list[str] | None = None, app=None) -> int:
    args = build_parser().parse_args(argv)
    if app is None:
        from app import create_app

        app = create_app(os.getenv("FLASK_ENV") or None)

    if args.command == "seed-kb":
        res = cmd_seed_kb(app)
    elif args.command == "cleanup-tokens":
        res = cmd_cleanup_tokens(app)
    elif args.command == "backup-db":
        res = cmd_backup_db(app, output_path=args.output)
    else:
        res = cmd_check_config(app)

    print(json.dumps(res, indent=2))
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
