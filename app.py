"""
Flask REST API — AI Legal Aid Multi-Agent System (Production)

Application factory assembling modular route Blueprints:
  /api/auth        — login, signup, Google, forgot-password, OTP
  /api/dashboard   — stats, notifications
  /api/cases       — CRUD consultations + chat
  /api/documents   — upload, parse, analyse, contract-review, compliance
  /api/reports     — generate, download PDF
  /api/assistant   — conversational legal Q&A
  /api/admin       — user management, analytics, knowledge base (admin only)
  /api/health      — health check
"""

import logging
import os

from flask import Flask, jsonify, request
from flask_cors import CORS
from flask_migrate import Migrate
from sqlalchemy import event
from werkzeug.exceptions import HTTPException

import config
from auth import hash_password
from logging_config import configure_logging
from models import User, db
from routes.admin import admin_bp
from routes.assistant import assistant_bp
from routes.auth import auth_bp
from routes.cases import cases_bp
from routes.dashboard import dashboard_bp
from routes.docs import docs_bp
from routes.documents import documents_bp
from routes.health import health_bp
from routes.helpers import InvalidJSONError
from routes.knowledge import knowledge_bp
from routes.lawyer import lawyer_bp
from routes.reports import reports_bp
from routes.research import research_bp
from routes.resources import resources_bp
from routes.templates import templates_bp
from routes.tools import tools_bp
from services.http_cache import register_http_cache
from services.metrics import register_metrics
from services.rate_limiter import register_rate_limiter
from services.security_headers import register_security_headers
from services.session_store import SessionStore
from utils.validators import ValidationError

logger = logging.getLogger(__name__)


def create_app(config_name: str | None = None, config_overrides: dict | None = None):
    """Create and configure the JURISAI Flask application."""
    app = Flask(
        __name__,
        static_folder="static",
        static_url_path="/static",
        template_folder="templates",
    )
    cfg_cls = config.get_config(config_name)
    app.config.from_object(cfg_cls)
    if config_overrides:
        app.config.update(config_overrides)

    cors_origins = app.config.get("CORS_ORIGINS", "*")
    if isinstance(cors_origins, list) and cors_origins == ["*"]:
        cors_origins = "*"
    CORS(app, resources={r"/api/*": {"origins": cors_origins}})

    configure_logging(app)

    app.config.setdefault("SQLALCHEMY_DATABASE_URI", config.DATABASE_URL)
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
    app.config.setdefault("MAX_CONTENT_LENGTH", config.MAX_UPLOAD_MB * 1024 * 1024)
    app.config.setdefault("SECRET_KEY", config.SECRET_KEY)

    upload_dir = app.config.get("UPLOAD_FOLDER", config.UPLOAD_FOLDER)
    reports_dir = app.config.get("REPORTS_FOLDER", config.REPORTS_FOLDER)

    db.init_app(app)
    Migrate(app, db)
    _configure_sqlite_pragmas(app)

    os.makedirs(upload_dir, exist_ok=True)
    os.makedirs(reports_dir, exist_ok=True)

    with app.app_context():
        db.create_all()
        _ensure_schema_columns()
        _seed_admin()

    # Bounded TTL/LRU store for active session orchestrators
    app.extensions["session_store"] = SessionStore(
        max_sessions=app.config.get("SESSION_MAX_COUNT", 500),
        ttl_seconds=app.config.get("SESSION_TTL_SECONDS", 3600),
    )
    register_rate_limiter(app)
    register_security_headers(app)
    register_http_cache(app)
    register_metrics(app)

    for bp in (
        health_bp,
        docs_bp,
        auth_bp,
        dashboard_bp,
        cases_bp,
        documents_bp,
        reports_bp,
        assistant_bp,
        knowledge_bp,
        research_bp,
        resources_bp,
        templates_bp,
        tools_bp,
        lawyer_bp,
        admin_bp,
    ):
        app.register_blueprint(bp)

    @app.errorhandler(ValidationError)
    def handle_validation_error(exc):
        return exc.to_response()

    @app.errorhandler(InvalidJSONError)
    def handle_invalid_json(exc):
        return jsonify({"error": exc.description, "code": "INVALID_JSON"}), 400

    @app.errorhandler(HTTPException)
    def handle_http_exception(exc):
        if request.path.startswith("/api/"):
            return jsonify({"error": exc.description, "code": f"HTTP_{exc.code}"}), exc.code
        return exc

    @app.errorhandler(Exception)
    def handle_unexpected_error(exc):
        logger.exception("Unhandled error on %s %s: %s", request.method, request.path, exc)
        if request.path.startswith("/api/"):
            return jsonify({"error": "Internal server error", "code": "INTERNAL_ERROR"}), 500
        return "Internal server error", 500

    @app.after_request
    def add_api_version_header(response):
        if request.path.startswith("/api/"):
            response.headers.setdefault("X-API-Version", request.environ.get("jurisai.api_version", "v1"))
        return response

    app.wsgi_app = _ApiVersionPrefixMiddleware(app.wsgi_app)

    return app


class _ApiVersionPrefixMiddleware:
    """Rewrite /api/v1/* requests to /api/* for backward-compatible API versioning."""

    def __init__(self, wsgi_app):
        self.wsgi_app = wsgi_app

    def __call__(self, environ, start_response):
        path = environ.get("PATH_INFO", "")
        if path.startswith("/api/v1/"):
            environ["PATH_INFO"] = "/api/" + path[len("/api/v1/"):]
            environ["jurisai.api_version"] = "v1"
        elif path == "/api/v1":
            environ["PATH_INFO"] = "/api"
            environ["jurisai.api_version"] = "v1"
        return self.wsgi_app(environ, start_response)


def _configure_sqlite_pragmas(app):
    """Enable SQLite foreign-key enforcement and WAL journal mode for file DBs."""
    uri = str(app.config.get("SQLALCHEMY_DATABASE_URI", ""))
    if not uri.startswith("sqlite"):
        return
    is_memory = ":memory:" in uri
    with app.app_context():
        @event.listens_for(db.engine, "connect")
        def _set_sqlite_pragmas(dbapi_connection, _connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            if not is_memory:
                cursor.execute("PRAGMA journal_mode=WAL")
            cursor.close()


def _ensure_schema_columns():
    """Add new columns safely to existing SQLite tables if missing."""
    from sqlalchemy import inspect, text

    inspector = inspect(db.engine)
    if "cases" in inspector.get_table_names():
        cols = {c["name"] for c in inspector.get_columns("cases")}
        if "compliance" not in cols:
            db.session.execute(text("ALTER TABLE cases ADD COLUMN compliance TEXT"))
            db.session.commit()


def _seed_admin():
    """Create a default admin account if none exists (inside active app_context)."""
    if not User.query.filter_by(role="admin").first():
        admin = User(
            email="admin@legalaid.ai",
            password_hash=hash_password("Admin@1234"),
            full_name="System Administrator",
            role="admin",
            is_verified=True,
        )
        db.session.add(admin)
        db.session.commit()


application = create_app()

if __name__ == "__main__":
    print("🏛️  AI Legal Aid System (Production) starting…")
    print("   ✅ Open: http://127.0.0.1:5000")
    print("   🔑 Default admin: admin@legalaid.ai / Admin@1234")
    application.run(debug=False, host="127.0.0.1", port=5000, threaded=True)
