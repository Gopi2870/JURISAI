"""Case management and consultation chat Blueprint (/api/cases/*)."""

import json
import logging
from datetime import datetime, timezone
from flask import Blueprint, Response, current_app, g, jsonify, request

import config
from agents.triage_agent import triage_issue
from auth import login_required
from models import Case, CaseDeadline, CaseNote, db
from orchestrator import LegalAidOrchestrator
from routes.helpers import (
    get_json_body,
    notify_user,
    paginate_and_sort,
    pop_session_orch,
    set_session_orch,
)
from services.agent_pipeline import get_or_restore_orchestrator, process_case_message
from services.binder_service import build_case_binder_zip
from services.case_workflow import next_stage_for, validate_stage_transition
from services.doc_exporter import export_draft_bytes
from services.query_optimizer import batch_case_resource_counts
from services.safety_guard import sanitize_prompt_text
from services.streaming import build_sse_response, format_sse, iter_text_chunks
from utils.validators import ValidationError, require_non_empty_str, validate_bool, validate_choice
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


@cases_bp.route("", methods=["POST"])
@login_required
def create_case():
    data = get_json_body()
    title = require_non_empty_str(data, "title", max_len=255)
    case_type_raw = require_non_empty_str(data, "case_type", max_len=50)
    case_type = validate_choice(case_type_raw, config.LEGAL_DOMAINS, "case_type")
    urgency = validate_choice(data.get("urgency"), config.URGENCY_LEVELS, "urgency", default="medium")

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
        case.title = require_non_empty_str(data, "title", max_len=255, message="title cannot be empty")
    if "status" in data:
        case.status = validate_choice(data["status"], config.CASE_STATUSES, "status")
    if "urgency" in data:
        case.urgency = validate_choice(data["urgency"], config.URGENCY_LEVELS, "urgency")
    if "description" in data:
        case.description = (data["description"] or "").strip()
    if "stage" in data:
        case.stage = validate_stage_transition(case.stage, str(data["stage"] or ""))

    case.updated_at = datetime.now(timezone.utc)
    db.session.add(case)
    db.session.commit()
    return jsonify({"case": case.to_dict()})


@cases_bp.route("/<case_id>/advance", methods=["POST"])
@login_required
def advance_case_stage(case_id):
    case = Case.query.filter_by(id=case_id, user_id=g.current_user.id).first_or_404()
    data = get_json_body()
    previous_stage = case.stage or "consultation_form"
    requested = data.get("target_stage")
    if requested is not None:
        target = validate_stage_transition(previous_stage, str(requested))
    else:
        nxt = next_stage_for(previous_stage)
        if nxt is None:
            raise ValidationError(
                f"Case is already at terminal stage '{previous_stage}'",
                code="INVALID_STAGE_TRANSITION",
                field="stage",
            )
        target = validate_stage_transition(previous_stage, nxt)

    case.stage = target
    if target == "complete":
        case.status = "complete"
    case.updated_at = datetime.now(timezone.utc)
    db.session.commit()

    orch = get_or_restore_orchestrator(case, current_app._get_current_object())
    orch.stage = target
    set_session_orch(case.id, orch)

    return jsonify({"case": case.to_dict(), "previous_stage": previous_stage, "stage": target})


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
    raw_message = (data.get("message") or "").strip()
    if not raw_message:
        return jsonify({"error": "message required"}), 400
    message = sanitize_prompt_text(raw_message, field="message")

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


@cases_bp.route("/<case_id>/chat/stream", methods=["POST"])
@login_required
def case_chat_stream(case_id):
    """Stream case consultation reply chunks over Server-Sent Events (SSE)."""
    case = Case.query.filter_by(id=case_id, user_id=g.current_user.id).first_or_404()
    data = get_json_body()
    raw_message = (data.get("message") or "").strip()
    if not raw_message:
        return jsonify({"error": "message required"}), 400
    message = sanitize_prompt_text(raw_message, field="message")
    uid = g.current_user.id
    app_obj = current_app._get_current_object()

    def _generate():
        yield format_sse("stage", {"case_id": case.id, "stage": case.stage or "intake"})
        try:
            payload = process_case_message(
                case=case,
                user_id=uid,
                message=message,
                app=app_obj,
            )
        except WatsonXError as exc:
            logger.warning("WatsonX error during case_chat_stream %s: %s", case_id, exc)
            yield format_sse("error", {"error": "AI service temporarily unavailable"})
            return

        for chunk in iter_text_chunks(payload.get("reply") or "", chunk_size=48):
            yield format_sse("chunk", {"delta": chunk})
        yield format_sse("done", payload)

    return build_sse_response(_generate())


@cases_bp.route("/<case_id>/notes", methods=["GET"])
@login_required
def list_case_notes(case_id):
    case = Case.query.filter_by(id=case_id, user_id=g.current_user.id).first_or_404()
    notes = CaseNote.query.filter_by(case_id=case.id).order_by(CaseNote.created_at.desc()).all()
    return jsonify({"notes": [n.to_dict() for n in notes]})


@cases_bp.route("/<case_id>/notes", methods=["POST"])
@login_required
def add_case_note(case_id):
    case = Case.query.filter_by(id=case_id, user_id=g.current_user.id).first_or_404()
    data = get_json_body()
    content = require_non_empty_str(data, "content", max_len=5000)
    is_internal = validate_bool(data["is_internal"], "is_internal") if "is_internal" in data else False

    note = CaseNote(
        case_id=case.id,
        user_id=g.current_user.id,
        author_role=g.current_user.role,
        content=content,
        is_internal=is_internal,
    )
    db.session.add(note)
    db.session.commit()
    return jsonify({"note": note.to_dict()}), 201


@cases_bp.route("/<case_id>/notes/<note_id>", methods=["PATCH"])
@login_required
def update_case_note(case_id, note_id):
    case = Case.query.filter_by(id=case_id, user_id=g.current_user.id).first_or_404()
    note = CaseNote.query.filter_by(id=note_id, case_id=case.id).first_or_404()
    data = get_json_body()
    if "content" in data:
        note.content = require_non_empty_str(data, "content", max_len=5000, message="content cannot be empty")
    if "is_internal" in data:
        note.is_internal = validate_bool(data["is_internal"], "is_internal")
    db.session.commit()
    return jsonify({"note": note.to_dict()})


@cases_bp.route("/<case_id>/notes/<note_id>", methods=["DELETE"])
@login_required
def delete_case_note(case_id, note_id):
    case = Case.query.filter_by(id=case_id, user_id=g.current_user.id).first_or_404()
    note = CaseNote.query.filter_by(id=note_id, case_id=case.id).first_or_404()
    db.session.delete(note)
    db.session.commit()
    return jsonify({"deleted": note_id})


def _case_to_markdown(case: Case, docs: list[dict], notes: list[dict]) -> str:
    lines = [
        f"# Case Export: {case.title}",
        "",
        f"- **Case ID:** `{case.id}`",
        f"- **Domain:** {case.case_type}",
        f"- **Status:** {case.status}",
        f"- **Urgency:** {case.urgency}",
        f"- **Jurisdiction:** {', '.join(x for x in (case.state, case.country) if x) or 'N/A'}",
        f"- **Stage:** {case.stage}",
        "",
        "## Description",
        case.description or "_No description provided._",
        "",
        "## Legal Research",
        case.research or "_Not generated yet._",
        "",
        "## Legal Advice",
        case.advice or "_Not generated yet._",
        "",
        "## Draft Document",
        case.document or "_No draft generated._",
        "",
        "## Attached Documents",
    ]
    if docs:
        lines.extend(f"- {d['original_name']} ({d['doc_category']}, {d['file_type']})" for d in docs)
    else:
        lines.append("_None_")
    lines.extend(["", "## Case Notes"])
    if notes:
        lines.extend(f"- [{n.get('author_role', 'user')}] {n['content']}" for n in notes)
    else:
        lines.append("_None_")
    return "\n".join(lines) + "\n"


@cases_bp.route("/<case_id>/export", methods=["GET"])
@login_required
def export_case(case_id):
    case = Case.query.filter_by(id=case_id, user_id=g.current_user.id).first_or_404()
    fmt = (request.args.get("format") or "json").strip().lower()
    if fmt not in ("json", "md"):
        raise ValidationError(
            "Unsupported export format. Allowed: json, md",
            code="INVALID_EXPORT_FORMAT",
            field="format",
        )

    docs = [d.to_dict() for d in case.documents.all()]
    reports = [r.to_dict() for r in case.reports.all()]
    notes = [n.to_dict() for n in CaseNote.query.filter_by(case_id=case.id).order_by(CaseNote.created_at.asc()).all()]

    if fmt == "md":
        md_body = _case_to_markdown(case, docs, notes)
        return Response(
            md_body,
            mimetype="text/markdown; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="case_{case.id[:8]}.md"'},
        )

    payload = {
        "case": case.to_dict(brief=False),
        "documents": docs,
        "reports": reports,
        "notes": notes,
        "exported_at": datetime.now(timezone.utc).isoformat(),
    }
    return Response(
        json.dumps(payload, indent=2),
        mimetype="application/json",
        headers={"Content-Disposition": f'attachment; filename="case_{case.id[:8]}.json"'},
    )


def _parse_due_date(raw: str) -> datetime:
    text = (raw or "").strip()
    if not text:
        raise ValidationError("due_date is required", code="MISSING_FIELD", field="due_date")
    try:
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except ValueError as exc:
        raise ValidationError(
            "Invalid due_date ISO-8601 format",
            code="INVALID_DATE",
            field="due_date",
        ) from exc


@cases_bp.route("/deadlines/upcoming", methods=["GET"])
@login_required
def list_upcoming_deadlines():
    """Return pending deadlines owned by current user ordered by earliest due_date."""
    deadlines = (
        CaseDeadline.query.filter_by(user_id=g.current_user.id, status="pending")
        .order_by(CaseDeadline.due_date.asc())
        .all()
    )
    return jsonify({"deadlines": [d.to_dict() for d in deadlines], "total": len(deadlines)})


@cases_bp.route("/<case_id>/deadlines", methods=["GET"])
@login_required
def list_case_deadlines(case_id):
    case = Case.query.filter_by(id=case_id, user_id=g.current_user.id).first_or_404()
    items = CaseDeadline.query.filter_by(case_id=case.id).order_by(CaseDeadline.due_date.asc()).all()
    return jsonify({"deadlines": [d.to_dict() for d in items]})


@cases_bp.route("/<case_id>/deadlines", methods=["POST"])
@login_required
def create_case_deadline(case_id):
    case = Case.query.filter_by(id=case_id, user_id=g.current_user.id).first_or_404()
    data = get_json_body()
    title = require_non_empty_str(data, "title", max_len=255)
    due_dt = _parse_due_date(str(data.get("due_date") or ""))
    priority = validate_choice(data.get("priority"), config.URGENCY_LEVELS, "priority", default="medium")
    notes = (data.get("notes") or "").strip() or None

    deadline = CaseDeadline(
        case_id=case.id,
        user_id=g.current_user.id,
        title=title,
        due_date=due_dt,
        priority=priority,
        status="pending",
        notes=notes,
    )
    db.session.add(deadline)
    db.session.commit()
    notify_user(
        g.current_user.id,
        "Deadline added",
        f"'{title}' due {due_dt.strftime('%Y-%m-%d')} for case '{case.title}'.",
        "info",
        f"/cases/{case.id}",
    )
    return jsonify({"deadline": deadline.to_dict()}), 201


@cases_bp.route("/<case_id>/deadlines/<deadline_id>", methods=["PATCH"])
@login_required
def update_case_deadline(case_id, deadline_id):
    case = Case.query.filter_by(id=case_id, user_id=g.current_user.id).first_or_404()
    dl = CaseDeadline.query.filter_by(id=deadline_id, case_id=case.id).first_or_404()
    data = get_json_body()
    if "title" in data:
        dl.title = require_non_empty_str(data, "title", max_len=255, message="title cannot be empty")
    if "due_date" in data:
        dl.due_date = _parse_due_date(str(data.get("due_date") or ""))
    if "priority" in data:
        dl.priority = validate_choice(data["priority"], config.URGENCY_LEVELS, "priority")
    if "status" in data:
        dl.status = validate_choice(data["status"], ("pending", "completed", "missed"), "status")
    if "notes" in data:
        dl.notes = (data["notes"] or "").strip() or None
    db.session.commit()
    return jsonify({"deadline": dl.to_dict()})


@cases_bp.route("/<case_id>/deadlines/<deadline_id>", methods=["DELETE"])
@login_required
def delete_case_deadline(case_id, deadline_id):
    case = Case.query.filter_by(id=case_id, user_id=g.current_user.id).first_or_404()
    dl = CaseDeadline.query.filter_by(id=deadline_id, case_id=case.id).first_or_404()
    db.session.delete(dl)
    db.session.commit()
    return jsonify({"deleted": deadline_id})


@cases_bp.route("/<case_id>/draft/export", methods=["GET"])
@login_required
def export_case_draft(case_id):
    """Export the case's drafted legal document in docx, pdf, or txt format."""
    case = Case.query.filter_by(id=case_id, user_id=g.current_user.id).first_or_404()
    if not case.document or not case.document.strip():
        return jsonify({"error": "No drafted document available for this case", "code": "NO_DRAFT_DOCUMENT"}), 400

    fmt = (request.args.get("format") or "txt").strip().lower()
    content_bytes, mimetype, ext = export_draft_bytes(case.document, case.title, fmt)
    return Response(
        content_bytes,
        mimetype=mimetype,
        headers={"Content-Disposition": f'attachment; filename="draft_{case.id[:8]}.{ext}"'},
    )


@cases_bp.route("/<case_id>/binder", methods=["GET"])
@login_required
def export_case_binder(case_id):
    """Download a ZIP evidence binder containing case summary, data, draft, and attachments."""
    case = Case.query.filter_by(id=case_id, user_id=g.current_user.id).first_or_404()
    docs = [d.to_dict() for d in case.documents.all()]
    notes = [n.to_dict() for n in CaseNote.query.filter_by(case_id=case.id).order_by(CaseNote.created_at.asc()).all()]
    md_summary = _case_to_markdown(case, docs, notes)
    upload_dir = current_app.config.get("UPLOAD_FOLDER", config.UPLOAD_FOLDER)
    zip_bytes = build_case_binder_zip(case, upload_dir, md_summary)
    return Response(
        zip_bytes,
        mimetype="application/zip",
        headers={"Content-Disposition": f'attachment; filename="case_binder_{case.id[:8]}.zip"'},
    )


@cases_bp.route("/triage", methods=["POST"])
@login_required
def triage_case_issue():
    """Classify an issue's legal domain, urgency, complexity, and escalation needs."""
    data = get_json_body()
    raw_description = require_non_empty_str(data, "description", max_len=10000)
    description = sanitize_prompt_text(raw_description, field="description")
    jurisdiction = (data.get("jurisdiction") or "").strip()[:100]
    use_ai = validate_bool(data["use_ai"], "use_ai") if "use_ai" in data else False

    result = triage_issue(description, jurisdiction=jurisdiction, use_ai=use_ai)
    return jsonify(result)


@cases_bp.route("/<case_id>/trace", methods=["GET"])
@login_required
def get_case_trace(case_id):
    """Return multi-agent reasoning trace and confidence metrics for a case."""
    case = Case.query.filter_by(id=case_id, user_id=g.current_user.id).first_or_404()
    steps = json.loads(case.agent_trace) if case.agent_trace else []
    confidences = [s.get("confidence", 0.0) for s in steps if isinstance(s, dict) and "confidence" in s]
    avg_conf = round(sum(confidences) / len(confidences), 4) if confidences else 0.0
    return jsonify({
        "case_id": case.id,
        "stage": case.stage,
        "steps": steps,
        "total_steps": len(steps),
        "average_confidence": avg_conf,
    })
