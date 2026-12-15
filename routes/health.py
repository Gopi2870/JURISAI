"""Static UI and health check Blueprint."""

import os
from flask import Blueprint, Response, current_app, jsonify, render_template
from sqlalchemy import text

import config
from models import db
from routes.helpers import active_session_count

health_bp = Blueprint("health", __name__)


def _app_version() -> str:
    version_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "VERSION")
    try:
        with open(version_path, "r", encoding="utf-8") as fh:
            return fh.read().strip() or "1.0.0"
    except OSError:
        return "1.0.0"


@health_bp.route("/")
@health_bp.route("/index.html")
def serve_ui():
    return render_template("index.html")


@health_bp.route("/api/health")
def health():
    return jsonify({
        "status": "ok",
        "version": _app_version(),
        "active_sessions": active_session_count(),
    })


@health_bp.route("/api/health/live")
def health_live():
    """Lightweight liveness probe confirming the WSGI process is responsive."""
    return jsonify({"status": "alive"})


@health_bp.route("/api/health/ready")
def health_ready():
    """Readiness probe verifying DB connectivity and writable artifact directories."""
    checks: dict[str, str] = {}
    healthy = True

    try:
        db.session.execute(text("SELECT 1"))
        checks["database"] = "ok"
    except Exception as exc:
        healthy = False
        checks["database"] = f"error: {type(exc).__name__}"

    upload_dir = current_app.config.get("UPLOAD_FOLDER", config.UPLOAD_FOLDER)
    reports_dir = current_app.config.get("REPORTS_FOLDER", config.REPORTS_FOLDER)
    if (
        os.path.isdir(upload_dir)
        and os.access(upload_dir, os.W_OK)
        and os.path.isdir(reports_dir)
        and os.access(reports_dir, os.W_OK)
    ):
        checks["storage"] = "ok"
    else:
        healthy = False
        checks["storage"] = "error: storage directories unavailable"

    status_code = 200 if healthy else 503
    return jsonify({
        "status": "ready" if healthy else "degraded",
        "checks": checks,
        "active_sessions": active_session_count(),
    }), status_code


@health_bp.route("/api/metrics")
def metrics():
    """Expose Prometheus-compatible runtime request, latency, and session metrics."""
    registry = current_app.extensions.get("metrics_registry")
    if registry is None:
        return Response("# metrics disabled\n", mimetype="text/plain")
    body = registry.render_prometheus(active_sessions=active_session_count())
    return Response(body, mimetype="text/plain; version=0.0.4; charset=utf-8")
