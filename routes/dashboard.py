"""Dashboard and notification routes Blueprint (/api/dashboard, /api/notifications/*)."""

import json
from collections import Counter
from datetime import datetime, timezone
from flask import Blueprint, g, jsonify

from auth import login_required
from models import Case, CaseDeadline, Document, Report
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


@dashboard_bp.route("/dashboard/insights", methods=["GET"])
@login_required
def dashboard_insights():
    """Aggregate case breakdown, compliance score, document risk, and deadline insights."""
    uid = g.current_user.id
    cases = Case.query.filter_by(user_id=uid).all()
    docs = Document.query.filter_by(user_id=uid).all()
    deadlines = CaseDeadline.query.filter_by(user_id=uid, status="pending").all()

    by_domain = Counter(c.case_type for c in cases)
    by_urgency = Counter(c.urgency for c in cases)
    by_status = Counter(c.status for c in cases)

    comp_scores: list[float] = []
    for c in cases:
        if not c.compliance:
            continue
        try:
            parsed = json.loads(c.compliance)
            score = parsed.get("compliance_score") if isinstance(parsed, dict) else None
            if isinstance(score, (int, float)):
                comp_scores.append(float(score))
        except (TypeError, ValueError):
            pass

    high_risk_docs = 0
    for d in docs:
        if not d.analysis:
            continue
        try:
            parsed = json.loads(d.analysis)
            if isinstance(parsed, dict) and str(parsed.get("risk_score", "")).lower() == "high":
                high_risk_docs += 1
        except (TypeError, ValueError):
            pass

    now = datetime.now(timezone.utc)
    overdue_deadlines = 0
    for dl in deadlines:
        due = dl.due_date.replace(tzinfo=timezone.utc) if dl.due_date.tzinfo is None else dl.due_date
        if due < now:
            overdue_deadlines += 1

    avg_comp = round(sum(comp_scores) / len(comp_scores), 1) if comp_scores else None
    return jsonify({
        "total_cases": len(cases),
        "by_domain": dict(by_domain),
        "by_urgency": dict(by_urgency),
        "by_status": dict(by_status),
        "avg_compliance_score": avg_comp,
        "high_risk_docs": high_risk_docs,
        "pending_deadlines": len(deadlines),
        "overdue_deadlines": overdue_deadlines,
    })
