"""Dashboard and notification routes Blueprint (/api/dashboard, /api/notifications/*)."""

from flask import Blueprint, g, jsonify

from auth import login_required
from models import Case, Document, Notification, Report, db

dashboard_bp = Blueprint("dashboard", __name__, url_prefix="/api")


@dashboard_bp.route("/dashboard", methods=["GET"])
@login_required
def dashboard():
    uid = g.current_user.id

    recent_cases = Case.query.filter_by(user_id=uid).order_by(Case.updated_at.desc()).limit(5).all()
    pending_cases = Case.query.filter_by(user_id=uid, status="active").count()
    total_docs = Document.query.filter_by(user_id=uid).count()
    total_reports = Report.query.filter_by(user_id=uid).count()
    unread_notifs = Notification.query.filter_by(user_id=uid, is_read=False).count()
    notifications = (
        Notification.query.filter_by(user_id=uid)
        .order_by(Notification.created_at.desc())
        .limit(10)
        .all()
    )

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
    notif = Notification.query.filter_by(id=notif_id, user_id=g.current_user.id).first_or_404()
    notif.is_read = True
    db.session.commit()
    return jsonify({"ok": True})


@dashboard_bp.route("/notifications/read-all", methods=["POST"])
@login_required
def mark_all_read():
    # synchronize_session=False is required for bulk UPDATE in SQLAlchemy 2.x
    Notification.query.filter_by(user_id=g.current_user.id, is_read=False).update(
        {"is_read": True}, synchronize_session=False
    )
    db.session.commit()
    return jsonify({"ok": True})
