"""Document upload, parsing, analysis, contract review, and compliance Blueprint (/api/documents/*)."""

import json
import os
import uuid
from flask import Blueprint, current_app, g, jsonify, request

import config
from auth import login_required
from models import Case, Document, db
from routes.helpers import get_json_body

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
    docs = query.order_by(Document.created_at.desc()).all()
    return jsonify({"documents": [d.to_dict() for d in docs]})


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

    if not file.filename:
        return jsonify({"error": "Empty filename"}), 400

    ext = file.filename.rsplit(".", 1)[-1].lower() if "." in file.filename else ""
    if ext not in config.ALLOWED_EXTENSIONS:
        return jsonify({"error": f"File type .{ext} not allowed"}), 400

    upload_dir = _upload_folder()
    os.makedirs(upload_dir, exist_ok=True)
    safe_name = f"{uuid.uuid4()}.{ext}"
    save_path = os.path.join(upload_dir, safe_name)
    file.save(save_path)

    file_size = os.path.getsize(save_path)

    from agents.document_parser_agent import extract_text

    extracted = extract_text(save_path, ext)

    doc = Document(
        user_id=g.current_user.id,
        case_id=case_id or None,
        filename=safe_name,
        original_name=file.filename,
        file_type=ext,
        file_size=file_size,
        doc_category=category,
        extracted_text=extracted,
    )
    db.session.add(doc)
    db.session.commit()

    return jsonify({"document": doc.to_dict()}), 201


@documents_bp.route("/<doc_id>", methods=["GET"])
@login_required
def get_document(doc_id):
    doc = Document.query.filter_by(id=doc_id, user_id=g.current_user.id).first_or_404()
    return jsonify({"document": doc.to_dict(include_text=True)})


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
    try:
        path = os.path.join(_upload_folder(), doc.filename)
        if os.path.exists(path):
            os.remove(path)
    except Exception:
        pass
    db.session.delete(doc)
    db.session.commit()
    return jsonify({"deleted": doc_id})
