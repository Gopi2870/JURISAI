"""Lawyer case review and annotation workflow Blueprint (/api/lawyer/*)."""

from datetime import datetime, timezone
from flask import Blueprint, g, jsonify, request

import config
from auth import login_required, role_required
from models import Case, CaseNote, db
from routes.helpers import get_json_body, notify_user, paginate_and_sort
from services.audit_service import record_audit_event
from services.query_optimizer import batch_case_resource_counts
from utils.validators import require_non_empty_str, validate_bool, validate_choice

lawyer_bp = Blueprint("lawyer", __name__, url_prefix="/api/lawyer")


@lawyer_bp.route("/cases", methods=["GET"])
@login_required
@role_required("lawyer", "admin")
def lawyer_list_cases():
    """List client cases available for lawyer review with domain, status, and urgency filters."""
    status = (request.args.get("status") or "").strip().lower()
    domain = (request.args.get("domain") or "").strip().lower()
    urgency = (request.args.get("urgency") or "").strip().lower()

    query = Case.query
    if status:
        query = query.filter_by(status=status)
    if domain:
        query = query.filter_by(case_type=domain)
    if urgency:
        query = query.filter_by(urgency=urgency)

    cases, meta = paginate_and_sort(
        query,
        sort_columns={
            "updated_at": Case.updated_at,
            "created_at": Case.created_at,
            "urgency": Case.urgency,
            "status": Case.status,
        },
        default_sort="updated_at",
    )
    counts_map = batch_case_resource_counts([c.id for c in cases])
    serialized = []
    for c in cases:
        item = c.to_dict()
        item.update(counts_map.get(c.id, {"document_count": 0, "report_count": 0, "note_count": 0}))
        serialized.append(item)

    return jsonify({
        "cases": serialized,
        "pagination": meta,
        "total": meta["total"],
        "page": meta["page"],
        "per_page": meta["per_page"],
        "pages": meta["pages"],
    })


@lawyer_bp.route("/cases/<case_id>", methods=["GET"])
@login_required
@role_required("lawyer", "admin")
def lawyer_get_case(case_id):
    """Retrieve detailed case record, attached documents, and notes for legal review."""
    case = db.session.get(Case, case_id)
    if case is None:
        return jsonify({"error": "Case not found", "code": "HTTP_404"}), 404
    docs = [d.to_dict() for d in case.documents.all()]
    notes = [
        n.to_dict()
        for n in CaseNote.query.filter_by(case_id=case.id).order_by(CaseNote.created_at.asc()).all()
    ]
    return jsonify({"case": case.to_dict(brief=False), "documents": docs, "notes": notes})


@lawyer_bp.route("/cases/<case_id>/review", methods=["POST"])
@login_required
@role_required("lawyer", "admin")
def lawyer_submit_review(case_id):
    """Attach a lawyer review note to a case, optionally update status, and notify client."""
    case = db.session.get(Case, case_id)
    if case is None:
        return jsonify({"error": "Case not found", "code": "HTTP_404"}), 404

    data = get_json_body()
    review_note = require_non_empty_str(data, "review_note", max_len=5000)
    is_internal = validate_bool(data["is_internal"], "is_internal") if "is_internal" in data else False

    if "status" in data and data["status"]:
        case.status = validate_choice(data["status"], config.CASE_STATUSES, "status")

    note = CaseNote(
        case_id=case.id,
        user_id=g.current_user.id,
        author_role=g.current_user.role,
        content=review_note,
        is_internal=is_internal,
    )
    case.updated_at = datetime.now(timezone.utc)
    db.session.add(note)
    db.session.commit()

    if not is_internal:
        notify_user(
            case.user_id,
            "Lawyer review posted",
            f"Legal review added to your case '{case.title}'.",
            "info",
            f"/cases/{case.id}",
        )

    record_audit_event(
        "lawyer.case_reviewed",
        user_id=g.current_user.id,
        resource_type="case",
        resource_id=case.id,
        details={"is_internal": is_internal, "status": case.status},
    )
    return jsonify({"note": note.to_dict(), "case": case.to_dict()}), 201
