"""Static UI and health check Blueprint."""

from flask import Blueprint, jsonify, send_from_directory

from routes.helpers import active_session_count

health_bp = Blueprint("health", __name__)


@health_bp.route("/")
@health_bp.route("/index.html")
def serve_ui():
    return send_from_directory(".", "index.html")


@health_bp.route("/api/health")
def health():
    return jsonify({"status": "ok", "active_sessions": active_session_count()})
