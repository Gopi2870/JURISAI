"""Agent pipeline service decoupling Flask routes from multi-agent orchestration."""

import json
import os
from datetime import datetime, timezone

from models import Case, Report, db
from orchestrator import LegalAidOrchestrator
from routes.helpers import get_session_orch, notify_user, set_session_orch
from services.storage_service import resolve_safe_path


def build_case_documents_context(case: Case, max_chars: int = 3000) -> str:
    """Build a concise, bounded evidence digest from all documents linked to *case*."""
    docs = case.documents.all()
    if not docs:
        return ""
    sections: list[str] = []
    remaining = max_chars
    for doc in docs:
        snippet = ""
        if doc.analysis:
            try:
                parsed = json.loads(doc.analysis)
                if isinstance(parsed, dict) and parsed.get("summary"):
                    snippet = f"Summary: {parsed['summary']}"
            except (TypeError, ValueError):
                pass
        if not snippet and doc.extracted_text:
            snippet = doc.extracted_text.strip()
        if not snippet:
            continue
        per_doc_limit = min(900, remaining)
        if per_doc_limit <= 0:
            break
        block = f"- [{doc.doc_category}] {doc.original_name}: {snippet[:per_doc_limit]}"
        sections.append(block)
        remaining -= len(block) + 1
    return "\n".join(sections)


def get_or_restore_orchestrator(case: Case, app) -> LegalAidOrchestrator:
    """Return an active orchestrator from the session store or rebuild it from DB state."""
    orch = get_session_orch(case.id)
    if orch is None:
        orch = LegalAidOrchestrator.from_dict(
            {
                "case_type": case.case_type,
                "country": case.country or "",
                "state": case.state or "",
                "language": case.language or "English",
                "urgency": case.urgency or "medium",
                "description": case.description or "",
                "document_context": build_case_documents_context(case),
                "history": json.loads(case.chat_history) if case.chat_history else [],
                "intake": json.loads(case.intake_data) if case.intake_data else None,
                "research": case.research or "",
                "advice": case.advice or "",
                "document": case.document or "",
                "compliance": json.loads(case.compliance) if case.compliance else None,
                "trace": json.loads(case.agent_trace) if case.agent_trace else [],
                "stage": "intake" if case.stage in (None, "", "consultation_form") else case.stage,
            },
            app=app,
        )
        set_session_orch(case.id, orch)
    return orch


def process_case_message(case: Case, user_id: str, message: str, app) -> dict:
    """Execute one consultation turn (plus downstream analysis if triggered) and persist state."""
    orch = get_or_restore_orchestrator(case, app)
    doc_ctx = build_case_documents_context(case)
    if doc_ctx:
        orch.document_context = doc_ctx
    result = orch.send(message)

    if result.get("trigger_analysis"):
        analysis = orch.run_analysis()
        reply = result["reply"] + "\n\n---\n\n" + analysis["reply"]
        stage = analysis["stage"]
        complete = analysis["complete"]
        outputs = analysis.get("outputs")
    else:
        reply = result["reply"]
        stage = result["stage"]
        complete = result["complete"]
        outputs = result.get("outputs")

    case.stage = orch.stage
    case.chat_history = json.dumps(orch.history)
    if orch.intake:
        case.intake_data = json.dumps(orch.intake)
    if orch.research:
        case.research = orch.research
    if orch.advice:
        case.advice = orch.advice
    if orch.document:
        case.document = orch.document
    if orch.compliance is not None:
        case.compliance = json.dumps(orch.compliance)
    if orch.trace:
        case.agent_trace = json.dumps(orch.trace)
    if complete:
        case.status = "complete"
        notify_user(
            user_id,
            "Consultation complete ✅",
            f"Your legal analysis for '{case.title}' is ready.",
            "success",
            f"/cases/{case.id}",
        )
    case.updated_at = datetime.now(timezone.utc)
    db.session.add(case)
    db.session.commit()

    return {
        "case_id": case.id,
        "stage": stage,
        "reply": reply,
        "complete": complete,
        "outputs": outputs,
    }


def generate_case_report(case: Case, user_id: str, client_name: str, reports_dir: str) -> tuple[Report, str, bool]:
    """Generate a Legal Aid report record and PDF artifact for a completed case."""
    intake_data = json.loads(case.intake_data) if case.intake_data else {}
    compliance_data = json.loads(case.compliance) if case.compliance else None

    doc_summaries: list[dict] = []
    first_analysis: dict | None = None
    for d in case.documents.all():
        parsed = {}
        if d.analysis:
            try:
                parsed = json.loads(d.analysis)
            except (TypeError, ValueError):
                parsed = {}
        if first_analysis is None and isinstance(parsed, dict) and parsed:
            first_analysis = parsed
        doc_summaries.append({
            "name": d.original_name,
            "category": d.doc_category,
            "risk_score": parsed.get("risk_score", "N/A") if isinstance(parsed, dict) else "N/A",
            "summary": (
                parsed.get("summary", "") if isinstance(parsed, dict) else ""
            ) or (d.extracted_text or "")[:160],
        })

    from agents.report_generator import generate_pdf, generate_report_content

    report_text = generate_report_content(
        case_title=case.title,
        case_type=case.case_type,
        jurisdiction=f"{case.country or ''}, {case.state or ''}".strip(", ") or "unspecified",
        intake_data=intake_data,
        research=case.research,
        advice=case.advice,
        document_analysis=first_analysis,
    )

    report = Report(
        case_id=case.id,
        user_id=user_id,
        title=f"Legal Aid Report — {case.title}",
        report_type="full",
        content=json.dumps({
            "text": report_text,
            "compliance": compliance_data,
            "documents": doc_summaries,
        }),
    )
    db.session.add(report)
    db.session.flush()

    os.makedirs(reports_dir, exist_ok=True)
    pdf_name = f"report_{report.id}.pdf"
    pdf_path = resolve_safe_path(reports_dir, pdf_name)
    ok = generate_pdf(
        report_text,
        case.title,
        client_name,
        pdf_path,
        compliance_data=compliance_data,
        document_summaries=doc_summaries or None,
    )
    if ok:
        report.file_path = pdf_name

    db.session.commit()
    notify_user(
        user_id,
        "Report ready 📄",
        f"Your report for '{case.title}' is ready to download.",
        "success",
    )
    return report, report_text, ok
