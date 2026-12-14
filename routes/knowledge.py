"""Knowledge Base search and retrieval Blueprint (/api/knowledge/*)."""

from flask import Blueprint, current_app, jsonify, request

from auth import login_required
from models import KnowledgeDoc, db
from routes.helpers import paginate_and_sort
from services.cache_service import app_cache

knowledge_bp = Blueprint("knowledge", __name__, url_prefix="/api/knowledge")


def _kb_cache_key(suffix: str) -> str:
    db_uri = current_app.config.get("SQLALCHEMY_DATABASE_URI", "default")
    return f"kb:{db_uri}:{suffix}"


@knowledge_bp.route("", methods=["GET"])
@login_required
def search_knowledge():
    search = (request.args.get("q") or "").strip()
    domain = (request.args.get("domain") or "").strip()
    jurisdiction = (request.args.get("jurisdiction") or "").strip()
    doc_type = (request.args.get("doc_type") or "").strip()
    qs_key = f"list:{search}:{domain}:{jurisdiction}:{doc_type}:{request.query_string.decode('utf-8', 'ignore')}"
    cache_key = _kb_cache_key(qs_key)

    cached = app_cache.get(cache_key)
    if cached is not None:
        resp = jsonify(cached)
        resp.headers["X-Cache"] = "HIT"
        return resp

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
    payload = {
        "docs": [d.to_dict() for d in docs],
        "pagination": meta,
        "total": meta["total"],
        "page": meta["page"],
        "per_page": meta["per_page"],
        "pages": meta["pages"],
    }
    app_cache.set(cache_key, payload, ttl=60.0)
    resp = jsonify(payload)
    resp.headers["X-Cache"] = "MISS"
    return resp


@knowledge_bp.route("/<doc_id>", methods=["GET"])
@login_required
def get_knowledge_doc(doc_id):
    cache_key = _kb_cache_key(f"doc:{doc_id}")
    cached = app_cache.get(cache_key)
    if cached is not None:
        resp = jsonify(cached)
        resp.headers["X-Cache"] = "HIT"
        return resp

    doc = db.session.get(KnowledgeDoc, doc_id)
    if doc is None:
        return jsonify({"error": "Knowledge document not found", "code": "HTTP_404"}), 404
    payload = {"doc": doc.to_dict(brief=False)}
    app_cache.set(cache_key, payload, ttl=60.0)
    resp = jsonify(payload)
    resp.headers["X-Cache"] = "MISS"
    return resp
