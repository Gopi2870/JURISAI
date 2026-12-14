"""Knowledge Base search and retrieval Blueprint (/api/knowledge/*)."""

from flask import Blueprint, jsonify, request

from auth import login_required
from models import KnowledgeDoc, db
from routes.helpers import paginate_and_sort

knowledge_bp = Blueprint("knowledge", __name__, url_prefix="/api/knowledge")


@knowledge_bp.route("", methods=["GET"])
@login_required
def search_knowledge():
    search = (request.args.get("q") or "").strip()
    domain = (request.args.get("domain") or "").strip()
    jurisdiction = (request.args.get("jurisdiction") or "").strip()
    doc_type = (request.args.get("doc_type") or "").strip()

    query = KnowledgeDoc.query
    if search:
        pattern = f"%{search}%"
        query = query.filter(
            (KnowledgeDoc.title.ilike(pattern)) | (KnowledgeDoc.content.ilike(pattern))
        )
    if domain:
        query = query.filter_by(domain=domain)
    if jurisdiction:
        query = query.filter_by(jurisdiction=jurisdiction)
    if doc_type:
        query = query.filter_by(doc_type=doc_type)

    docs, meta = paginate_and_sort(
        query,
        sort_columns={
            "created_at": KnowledgeDoc.created_at,
            "title": KnowledgeDoc.title,
            "domain": KnowledgeDoc.domain,
            "jurisdiction": KnowledgeDoc.jurisdiction,
        },
        default_sort="created_at",
    )
    return jsonify({
        "docs": [d.to_dict() for d in docs],
        "pagination": meta,
        "total": meta["total"],
        "page": meta["page"],
        "per_page": meta["per_page"],
        "pages": meta["pages"],
    })


@knowledge_bp.route("/<doc_id>", methods=["GET"])
@login_required
def get_knowledge_doc(doc_id):
    doc = db.session.get(KnowledgeDoc, doc_id)
    if doc is None:
        return jsonify({"error": "Knowledge document not found", "code": "HTTP_404"}), 404
    return jsonify({"doc": doc.to_dict(brief=False)})
