"""Case management and consultation chat Blueprint (/api/cases/*)."""

import logging
from datetime import datetime, timezone
from flask import Blueprint, current_app, g, jsonify, request

import config
from auth import login_required
from models import Case, db
from orchestrator import LegalAidOrchestrator
from routes.helpers import (
    get_json_body,
    notify_user,
    paginate_and_sort,
    pop_session_orch,
    set_session_orch,
)
from services.agent_pipeline import process_case_message
from watsonx_client import WatsonXError

logger = logging.getLogger(__name__)

cases_bp = Blueprint("cases", __name__, url_prefix="/api/cases")


@cases_bp.route("", methods=["GET"])
@login_required
def list_cases():
    uid = g.current_user.id
    search = request.args.get("q", "")
    status = request.args.get("status", "")
    domain = request.args.get("domain", "")

    query = Case.query.filter_by(user_id=uid)
    if search:
        query = query.filter(Case.title.ilike(f"%{search}%"))
    if status:
        query = query.filter_by(status=status)
    if domain:
        query = query.filter_by(case_type=domain)

    cases, meta = paginate_and_sort(
        query,
        sort_columns={
            "updated_at": Case.updated_at,
            "created_at": Case.created_at,
            "title": Case.title,
            "status": Case.status,
            "urgency": Case.urgency,
        },
        default_sort="updated_at",
    )
    return jsonify({
        "cases": [c.to_dict() for c in cases],
        "pagination": meta,
        "total": meta["total"],
        "page": meta["page"],
        "per_page": meta["per_page"],
        "pages": meta["pages"],
    })


@cases_bp.route("", methods=["POST"])
@login_required
def create_case():
    data = get_json_body()
    title = (data.get("title") or "").strip()
    case_type = (data.get("case_type") or "").strip().lower()
    urgency = (data.get("urgency") or "medium").strip().lower()

    if not title:
        return jsonify({"error": "title is required"}), 400
    if not case_type:
        return jsonify({"error": "case_type is required"}), 400
    if case_type not in config.LEGAL_DOMAINS:
        return jsonify({"error": f"Invalid case_type. Allowed: {', '.join(config.LEGAL_DOMAINS)}"}), 400
    if urgency not in config.URGENCY_LEVELS:
        return jsonify({"error": f"Invalid urgency. Allowed: {', '.join(config.URGENCY_LEVELS)}"}), 400

    case = Case(
        user_id=g.current_user.id,
        title=title,
        case_type=case_type,
        country=(data.get("country") or "").strip(),
        state=(data.get("state") or "").strip(),
        language=(data.get("language") or "English").strip() or "English",
        urgency=urgency,
        description=(data.get("description") or "").strip(),
    )
    db.session.add(case)
    db.session.commit()

    orch = LegalAidOrchestrator()
    orch.set_app(current_app._get_current_object())
    orch.set_consultation_context(
        case_type=case.case_type,
        country=case.country,
        state=case.state,
        language=case.language,
        urgency=case.urgency,
        description=case.description,
    )
    set_session_orch(case.id, orch)

    notify_user(
        g.current_user.id,
        "New case opened",
        f"Case '{case.title}' is ready for consultation.",
        "info",
        f"/cases/{case.id}",
    )

    return jsonify({"case": case.to_dict(brief=False)}), 201


@cases_bp.route("/<case_id>", methods=["GET"])
@login_required
def get_case(case_id):
    case = Case.query.filter_by(id=case_id, user_id=g.current_user.id).first_or_404()
    docs = [d.to_dict() for d in case.documents.all()]
    reports = [r.to_dict() for r in case.reports.all()]
    return jsonify({"case": case.to_dict(brief=False), "documents": docs, "reports": reports})


@cases_bp.route("/<case_id>", methods=["PATCH"])
@login_required
def update_case(case_id):
    case = Case.query.filter_by(id=case_id, user_id=g.current_user.id).first_or_404()
    data = get_json_body()
    if "title" in data:
        title = (data["title"] or "").strip()
        if not title:
            return jsonify({"error": "title cannot be empty"}), 400
        case.title = title
    if "status" in data:
        status = (data["status"] or "").strip().lower()
        if status not in config.CASE_STATUSES:
            return jsonify({"error": f"Invalid status. Allowed: {', '.join(config.CASE_STATUSES)}"}), 400
        case.status = status
    if "urgency" in data:
        urgency = (data["urgency"] or "").strip().lower()
        if urgency not in config.URGENCY_LEVELS:
            return jsonify({"error": f"Invalid urgency. Allowed: {', '.join(config.URGENCY_LEVELS)}"}), 400
        case.urgency = urgency
    if "description" in data:
        case.description = (data["description"] or "").strip()

    case.updated_at = datetime.now(timezone.utc)
    db.session.add(case)
    db.session.commit()
    return jsonify({"case": case.to_dict()})


@cases_bp.route("/<case_id>", methods=["DELETE"])
@login_required
def delete_case(case_id):
    case = Case.query.filter_by(id=case_id, user_id=g.current_user.id).first_or_404()
    db.session.delete(case)
    db.session.commit()
    pop_session_orch(case_id)
    return jsonify({"deleted": case_id})


@cases_bp.route("/<case_id>/chat", methods=["POST"])
@login_required
def case_chat(case_id):
    case = Case.query.filter_by(id=case_id, user_id=g.current_user.id).first_or_404()
    data = get_json_body()
    message = (data.get("message") or "").strip()
    if not message:
        return jsonify({"error": "message required"}), 400

    try:
        response_payload = process_case_message(
            case=case,
            user_id=g.current_user.id,
            message=message,
            app=current_app._get_current_object(),
        )
        return jsonify(response_payload)

    except WatsonXError as exc:
        logger.warning("WatsonX error during case_chat %s: %s", case_id, exc)
        return jsonify({"error": "AI service temporarily unavailable"}), 502
    except Exception as exc:
        logger.exception("Unexpected error during case_chat %s: %s", case_id, exc)
        return jsonify({"error": "Internal server error"}), 500
