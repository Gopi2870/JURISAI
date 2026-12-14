"""Document upload, parsing, analysis, contract review, and compliance Blueprint (/api/documents/*)."""

import json
import os
from flask import Blueprint, current_app, g, jsonify, request, send_from_directory

import config
from auth import login_required
from models import Case, Document, db
from routes.helpers import get_json_body, paginate_and_sort
from services.doc_diff import compare_texts
from services.storage_service import (
    StorageError,
    delete_stored_file,
    resolve_safe_path,
    sanitize_original_filename,
    save_uploaded_file,
    validate_uploaded_file_content,
)
from utils.validators import require_non_empty_str, validate_choice

documents_bp = Blueprint("documents", __name__, url_prefix="/api/documents")


def _upload_folder() -> str:
    return current_app.config.get("UPLOAD_FOLDER", config.UPLOAD_FOLDER)


@documents_bp.route("", methods=["GET"])
@login_required
def list_documents():
    uid = g.current_user.id
    case_id = request.args.get("case_id")
    category = request.args.get("category")
    query = Document.query.filter_by(user_id=uid)
    if case_id:
        query = query.filter_by(case_id=case_id)
    if category:
        query = query.filter_by(doc_category=category)
    docs, meta = paginate_and_sort(
        query,
        sort_columns={
            "created_at": Document.created_at,
            "original_name": Document.original_name,
            "file_size": Document.file_size,
            "doc_category": Document.doc_category,
        },
        default_sort="created_at",
    )
    return jsonify({
        "documents": [d.to_dict() for d in docs],
        "pagination": meta,
        "total": meta["total"],
        "page": meta["page"],
        "per_page": meta["per_page"],
        "pages": meta["pages"],
    })


def _ingest_single_upload(file, user_id: str, case_id: str | None, category: str) -> tuple[dict | None, str | None, str | None]:
    """Validate, extract text, and stage a Document ORM instance without committing."""
    if not file or not file.filename:
        return None, "Empty filename", "EMPTY_FILENAME"

    ext = file.filename.rsplit(".", 1)[-1].lower() if "." in file.filename else ""
    if ext not in config.ALLOWED_EXTENSIONS:
        return None, f"File type .{ext} not allowed", "DISALLOWED_EXTENSION"

    try:
        validate_uploaded_file_content(file, ext)
    except StorageError as exc:
        return None, str(exc), "INVALID_FILE_CONTENT"

    upload_dir = _upload_folder()
    safe_orig_name = sanitize_original_filename(file.filename, fallback_ext=ext)
    safe_name, save_path, file_size = save_uploaded_file(file, upload_dir, ext)

    from agents.document_parser_agent import extract_text

    extracted = extract_text(save_path, ext)
    doc = Document(
        user_id=user_id,
        case_id=case_id or None,
        filename=safe_name,
        original_name=safe_orig_name,
        file_type=ext,
        file_size=file_size,
        doc_category=category,
        extracted_text=extracted,
    )
    db.session.add(doc)
    db.session.flush()
    return doc.to_dict(), None, None


@documents_bp.route("/upload", methods=["POST"])
@login_required
def upload_document():
    if "file" not in request.files:
        return jsonify({"error": "No file provided"}), 400

    file = request.files["file"]
    case_id = (request.form.get("case_id") or "").strip() or None
    category = (request.form.get("category") or "general").strip().lower()
    if category not in config.DOC_CATEGORIES:
        category = "general"

    if case_id:
        owned_case = Case.query.filter_by(id=case_id, user_id=g.current_user.id).first()
        if not owned_case:
            return jsonify({"error": "Referenced case not found"}), 404

    doc_dict, err_msg, err_code = _ingest_single_upload(file, g.current_user.id, case_id, category)
    if err_msg:
        return jsonify({"error": err_msg, "code": err_code or "UPLOAD_ERROR"}), 400

    db.session.commit()
    return jsonify({"document": doc_dict}), 201


@documents_bp.route("/batch-upload", methods=["POST"])
@login_required
def batch_upload_documents():
    """Upload up to 10 documents in one multipart request, reporting per-file results."""
    files = request.files.getlist("files") or request.files.getlist("file")
    if not files:
        return jsonify({"error": "No files provided", "code": "MISSING_FILE"}), 400
    if len(files) > 10:
        return jsonify({"error": "Maximum 10 files per batch upload", "code": "TOO_MANY_FILES"}), 400

    case_id = (request.form.get("case_id") or "").strip() or None
    category = (request.form.get("category") or "general").strip().lower()
    if category not in config.DOC_CATEGORIES:
        category = "general"

    if case_id:
        owned_case = Case.query.filter_by(id=case_id, user_id=g.current_user.id).first()
        if not owned_case:
            return jsonify({"error": "Referenced case not found", "code": "CASE_NOT_FOUND"}), 404

    uploaded: list[dict] = []
    errors: list[dict] = []
    for f in files:
        doc_dict, err_msg, err_code = _ingest_single_upload(f, g.current_user.id, case_id, category)
        if err_msg:
            errors.append({"filename": getattr(f, "filename", ""), "error": err_msg, "code": err_code})
        else:
            uploaded.append(doc_dict)

    if uploaded:
        db.session.commit()

    status = 201 if uploaded else 400
    return jsonify({"documents": uploaded, "errors": errors, "uploaded_count": len(uploaded)}), status


@documents_bp.route("/<doc_id>", methods=["GET"])
@login_required
def get_document(doc_id):
    doc = Document.query.filter_by(id=doc_id, user_id=g.current_user.id).first_or_404()
    return jsonify({"document": doc.to_dict(include_text=True)})


@documents_bp.route("/<doc_id>", methods=["PATCH"])
@login_required
def update_document(doc_id):
    doc = Document.query.filter_by(id=doc_id, user_id=g.current_user.id).first_or_404()
    data = get_json_body()

    if "case_id" in data:
        raw_cid = data["case_id"]
        cid = raw_cid.strip() if isinstance(raw_cid, str) else ""
        if not cid:
            doc.case_id = None
        else:
            owned_case = Case.query.filter_by(id=cid, user_id=g.current_user.id).first()
            if not owned_case:
                return jsonify({"error": "Referenced case not found", "code": "CASE_NOT_FOUND"}), 404
            doc.case_id = cid

    cat_key = "doc_category" if "doc_category" in data else ("category" if "category" in data else None)
    if cat_key is not None:
        doc.doc_category = validate_choice(data[cat_key], config.DOC_CATEGORIES, "doc_category")

    if "original_name" in data:
        doc.original_name = require_non_empty_str(
            data, "original_name", max_len=255, message="original_name cannot be empty"
        )

    db.session.commit()
    return jsonify({"document": doc.to_dict()})


@documents_bp.route("/<doc_id>/download", methods=["GET"])
@login_required
def download_document(doc_id):
    doc = Document.query.filter_by(id=doc_id, user_id=g.current_user.id).first_or_404()
    upload_dir = _upload_folder()
    try:
        full_path = resolve_safe_path(upload_dir, doc.filename)
    except StorageError:
        return jsonify({"error": "Stored file path is invalid", "code": "STORAGE_ERROR"}), 400
    if not os.path.isfile(full_path):
        return jsonify({"error": "File not found on storage", "code": "HTTP_404"}), 404
    return send_from_directory(
        os.path.abspath(upload_dir),
        doc.filename,
        as_attachment=True,
        download_name=doc.original_name,
    )


@documents_bp.route("/<doc_id>/analyse", methods=["POST"])
@login_required
def analyse_document(doc_id):
    doc = Document.query.filter_by(id=doc_id, user_id=g.current_user.id).first_or_404()
    if not doc.extracted_text:
        return jsonify({"error": "No extracted text available for analysis"}), 400

    from agents.document_parser_agent import analyse_document as _analyse

    result = _analyse(doc.extracted_text, doc.doc_category)
    doc.analysis = json.dumps(result)
    db.session.commit()
    return jsonify({"analysis": result})


@documents_bp.route("/<doc_id>/contract-review", methods=["POST"])
@login_required
def contract_review(doc_id):
    doc = Document.query.filter_by(id=doc_id, user_id=g.current_user.id).first_or_404()
    if not doc.extracted_text:
        return jsonify({"error": "No text to review"}), 400

    data = get_json_body()
    party_role = data.get("party_role", "employee")
    jurisdiction = data.get("jurisdiction", "unspecified")

    from agents.contract_review_agent import run as contract_run

    result = contract_run(doc.extracted_text, party_role, jurisdiction)

    existing = json.loads(doc.analysis) if doc.analysis else {}
    existing["contract_review"] = result
    doc.analysis = json.dumps(existing)
    db.session.commit()
    return jsonify({"contract_review": result})


@documents_bp.route("/<doc_id>/compliance", methods=["POST"])
@login_required
def compliance_check(doc_id):
    doc = Document.query.filter_by(id=doc_id, user_id=g.current_user.id).first_or_404()
    data = get_json_body()
    jurisdiction = data.get("jurisdiction", "unspecified")
    domain = data.get("domain", doc.doc_category)
    scenario = data.get("scenario", "Document compliance review")

    from agents.compliance_agent import run as compliance_run

    result = compliance_run(scenario, jurisdiction, domain, doc.extracted_text or "")

    existing = json.loads(doc.analysis) if doc.analysis else {}
    existing["compliance"] = result
    doc.analysis = json.dumps(existing)
    db.session.commit()
    return jsonify({"compliance": result})


@documents_bp.route("/<doc_id>", methods=["DELETE"])
@login_required
def delete_document(doc_id):
    doc = Document.query.filter_by(id=doc_id, user_id=g.current_user.id).first_or_404()
    delete_stored_file(_upload_folder(), doc.filename)
    db.session.delete(doc)
    db.session.commit()
    return jsonify({"deleted": doc_id})


@documents_bp.route("/compare", methods=["POST"])
@login_required
def compare_documents():
    """Compare two owned documents (doc_a_id/doc_b_id) or raw text payloads."""
    data = get_json_body()
    doc_a_id = (data.get("doc_a_id") or "").strip() if isinstance(data.get("doc_a_id"), str) else ""
    doc_b_id = (data.get("doc_b_id") or "").strip() if isinstance(data.get("doc_b_id"), str) else ""

    if doc_a_id and doc_b_id:
        doc_a = Document.query.filter_by(id=doc_a_id, user_id=g.current_user.id).first()
        doc_b = Document.query.filter_by(id=doc_b_id, user_id=g.current_user.id).first()
        if not doc_a or not doc_b:
            return jsonify({"error": "Referenced document not found", "code": "HTTP_404"}), 404
        result = compare_texts(
            doc_a.extracted_text or "",
            doc_b.extracted_text or "",
            label_a=doc_a.original_name,
            label_b=doc_b.original_name,
        )
        return jsonify({"comparison": result})

    text_a = data.get("text_a")
    text_b = data.get("text_b")
    if not isinstance(text_a, str) or not isinstance(text_b, str):
        return jsonify({
            "error": "Provide either (doc_a_id and doc_b_id) or (text_a and text_b)",
            "code": "MISSING_FIELD",
        }), 400

    result = compare_texts(
        text_a,
        text_b,
        label_a=str(data.get("label_a") or "original"),
        label_b=str(data.get("label_b") or "revised"),
    )
    return jsonify({"comparison": result})


@documents_bp.route("/<doc_id>/playbook-check", methods=["POST"])
@login_required
def playbook_benchmark_document(doc_id):
    """Benchmark an uploaded document's clauses against standard legal playbooks."""
    doc = Document.query.filter_by(id=doc_id, user_id=g.current_user.id).first_or_404()
    if not doc.extracted_text:
        return jsonify({"error": "No extracted text available for playbook check"}), 400

    data = get_json_body()
    contract_type = str(data.get("contract_type") or doc.doc_category or "general")
    use_ai = bool(data.get("use_ai", False))

    from agents.playbook_agent import benchmark_contract

    result = benchmark_contract(doc.extracted_text, contract_type=contract_type, use_ai=use_ai)
    existing = json.loads(doc.analysis) if doc.analysis else {}
    existing["playbook"] = result
    doc.analysis = json.dumps(existing)
    db.session.commit()
    return jsonify({"playbook": result})
