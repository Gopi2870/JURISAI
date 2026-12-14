"""Reports generation, listing, PDF download, and deletion Blueprint."""

import json
import os
from flask import Blueprint, current_app, g, jsonify, send_from_directory

import config
from auth import login_required
from models import Case, Report, db
from routes.helpers import notify_user

reports_bp = Blueprint("reports", __name__, url_prefix="/api")


def _reports_folder() -> str:
    return current_app.config.get("REPORTS_FOLDER", config.REPORTS_FOLDER)


@reports_bp.route("/reports", methods=["GET"])
@login_required
def list_reports():
    reports = Report.query.filter_by(user_id=g.current_user.id).order_by(Report.created_at.desc()).all()
    return jsonify({"reports": [r.to_dict() for r in reports]})


@reports_bp.route("/cases/<case_id>/report", methods=["POST"])
@login_required
def generate_report(case_id):
    case = Case.query.filter_by(id=case_id, user_id=g.current_user.id).first_or_404()

    if not case.research or not case.advice:
        return jsonify({"error": "Case consultation must be complete before generating a report"}), 400

    intake_data = json.loads(case.intake_data) if case.intake_data else {}

    from agents.report_generator import generate_pdf, generate_report_content

    report_text = generate_report_content(
        case_title=case.title,
        case_type=case.case_type,
        jurisdiction=f"{case.country or ''}, {case.state or ''}".strip(", ") or "unspecified",
        intake_data=intake_data,
        research=case.research,
        advice=case.advice,
    )

    report = Report(
        case_id=case.id,
        user_id=g.current_user.id,
        title=f"Legal Aid Report — {case.title}",
        report_type="full",
        content=json.dumps({"text": report_text}),
    )
    db.session.add(report)
    db.session.flush()

    reports_dir = _reports_folder()
    os.makedirs(reports_dir, exist_ok=True)
    pdf_name = f"report_{report.id}.pdf"
    pdf_path = os.path.join(reports_dir, pdf_name)
    ok = generate_pdf(report_text, case.title, g.current_user.full_name, pdf_path)
    if ok:
        report.file_path = pdf_name

    db.session.commit()

    notify_user(
        g.current_user.id,
        "Report ready 📄",
        f"Your report for '{case.title}' is ready to download.",
        "success",
    )

    return jsonify({
        "report": report.to_dict(),
        "content": report_text,
        "pdf_ready": ok,
    }), 201


@reports_bp.route("/reports/<report_id>/download", methods=["GET"])
@login_required
def download_report(report_id):
    report = Report.query.filter_by(id=report_id, user_id=g.current_user.id).first_or_404()
    if not report.file_path:
        return jsonify({"error": "PDF not available"}), 404
    return send_from_directory(
        os.path.abspath(_reports_folder()),
        report.file_path,
        as_attachment=True,
        download_name=f"legal_aid_report_{report_id[:8]}.pdf",
    )


@reports_bp.route("/reports/<report_id>", methods=["DELETE"])
@login_required
def delete_report(report_id):
    report = Report.query.filter_by(id=report_id, user_id=g.current_user.id).first_or_404()
    try:
        if report.file_path:
            p = os.path.join(_reports_folder(), report.file_path)
            if os.path.exists(p):
                os.remove(p)
    except Exception:
        pass
    db.session.delete(report)
    db.session.commit()
    return jsonify({"deleted": report_id})
