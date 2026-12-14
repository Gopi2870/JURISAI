"""Reports generation, listing, PDF download, and deletion Blueprint."""

import os
from flask import Blueprint, current_app, g, jsonify, send_from_directory

import config
from auth import login_required
from models import Case, Report, db
from routes.helpers import paginate_and_sort
from services.agent_pipeline import generate_case_report
from services.storage_service import delete_stored_file
from services.task_queue import task_queue

reports_bp = Blueprint("reports", __name__, url_prefix="/api")


def _reports_folder() -> str:
    return current_app.config.get("REPORTS_FOLDER", config.REPORTS_FOLDER)


@reports_bp.route("/reports", methods=["GET"])
@login_required
def list_reports():
    query = Report.query.filter_by(user_id=g.current_user.id)
    reports, meta = paginate_and_sort(
        query,
        sort_columns={
            "created_at": Report.created_at,
            "title": Report.title,
            "report_type": Report.report_type,
        },
        default_sort="created_at",
    )
    return jsonify({
        "reports": [r.to_dict() for r in reports],
        "pagination": meta,
        "total": meta["total"],
        "page": meta["page"],
        "per_page": meta["per_page"],
        "pages": meta["pages"],
    })


@reports_bp.route("/cases/<case_id>/report", methods=["POST"])
@login_required
def generate_report(case_id):
    case = Case.query.filter_by(id=case_id, user_id=g.current_user.id).first_or_404()

    if not case.research or not case.advice:
        return jsonify({"error": "Case consultation must be complete before generating a report"}), 400

    report, report_text, ok = generate_case_report(
        case=case,
        user_id=g.current_user.id,
        client_name=g.current_user.full_name,
        reports_dir=_reports_folder(),
    )

    return jsonify({
        "report": report.to_dict(),
        "content": report_text,
        "pdf_ready": ok,
    }), 201


@reports_bp.route("/cases/<case_id>/report/async", methods=["POST"])
@login_required
def generate_report_async(case_id):
    """Queue asynchronous Legal Aid report + PDF generation and return a 202 job_id."""
    case = Case.query.filter_by(id=case_id, user_id=g.current_user.id).first_or_404()
    if not case.research or not case.advice:
        return jsonify({"error": "Case consultation must be complete before generating a report"}), 400

    app_obj = current_app._get_current_object()
    uid = g.current_user.id
    client_name = g.current_user.full_name
    reports_dir = _reports_folder()

    def _run_report_job():
        with app_obj.app_context():
            try:
                scoped_case = db.session.get(Case, case_id)
                report, _text, ok = generate_case_report(
                    case=scoped_case,
                    user_id=uid,
                    client_name=client_name,
                    reports_dir=reports_dir,
                )
                return {"report_id": report.id, "pdf_ready": ok}
            finally:
                db.session.remove()

    job_id = task_queue.submit(_run_report_job, owner_id=uid, job_type="report_generation")
    return jsonify({"job_id": job_id, "status": "pending", "poll_url": f"/api/jobs/{job_id}"}), 202


@reports_bp.route("/jobs/<job_id>", methods=["GET"])
@login_required
def get_job_status(job_id):
    """Check status and result of a background job owned by the current user."""
    job = task_queue.get_job(job_id, owner_id=g.current_user.id)
    if job is None:
        return jsonify({"error": "Job not found", "code": "HTTP_404"}), 404
    return jsonify({"job": job})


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
    if report.file_path:
        delete_stored_file(_reports_folder(), report.file_path)
    db.session.delete(report)
    db.session.commit()
    return jsonify({"deleted": report_id})
