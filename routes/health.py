"""Static UI and health check Blueprint."""

from flask import Blueprint, jsonify, render_template

from routes.helpers import active_session_count

health_bp = Blueprint("health", __name__)


@health_bp.route("/")
@health_bp.route("/index.html")
def serve_ui():
    return render_template("index.html")


@health_bp.route("/api/health")
def health():
    return jsonify({"status": "ok", "active_sessions": active_session_count()})
