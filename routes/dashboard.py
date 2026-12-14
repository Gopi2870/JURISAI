"""Dashboard and notification routes Blueprint (/api/dashboard, /api/notifications/*)."""

from flask import Blueprint, g, jsonify

from auth import login_required
from models import Case, Document, Report
from services import notification_service

dashboard_bp = Blueprint("dashboard", __name__, url_prefix="/api")


@dashboard_bp.route("/dashboard", methods=["GET"])
@login_required
def dashboard():
    uid = g.current_user.id

    recent_cases = Case.query.filter_by(user_id=uid).order_by(Case.updated_at.desc()).limit(5).all()
    pending_cases = Case.query.filter_by(user_id=uid, status="active").count()
    total_docs = Document.query.filter_by(user_id=uid).count()
    total_reports = Report.query.filter_by(user_id=uid).count()
    unread_notifs = notification_service.unread_count(uid)
    notifications = notification_service.list_user_notifications(uid, limit=10)

    return jsonify({
        "stats": {
            "recent_cases": len(recent_cases),
            "pending_cases": pending_cases,
            "total_documents": total_docs,
            "total_reports": total_reports,
            "unread_notifications": unread_notifs,
        },
        "recent_cases": [c.to_dict() for c in recent_cases],
        "notifications": [n.to_dict() for n in notifications],
    })


@dashboard_bp.route("/notifications/<notif_id>/read", methods=["PATCH"])
@login_required
def mark_notification_read(notif_id):
    notif = notification_service.mark_read(g.current_user.id, notif_id)
    if notif is None:
        return jsonify({"error": "Notification not found"}), 404
    return jsonify({"ok": True})


@dashboard_bp.route("/notifications/read-all", methods=["POST"])
@login_required
def mark_all_read():
    notification_service.mark_all_read(g.current_user.id)
    return jsonify({"ok": True})
