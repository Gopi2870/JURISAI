"""Dedicated Legal Research Search Blueprint (/api/research/*)."""

import logging
from flask import Blueprint, current_app, jsonify

import config
from agents.rag_agent import _retrieve_knowledge, run as rag_run
from auth import login_required
from models import db
from routes.helpers import get_json_body
from services.citation_verifier import verify_citations
from services.safety_guard import sanitize_prompt_text
from utils.validators import require_non_empty_str, validate_bool, validate_choice
from watsonx_client import WatsonXError

logger = logging.getLogger(__name__)

research_bp = Blueprint("research", __name__, url_prefix="/api/research")


@research_bp.route("/search", methods=["POST"])
@login_required
def search_legal_research():
    """Search ranked KB statutes/precedents and optionally synthesize an AI legal brief."""
    data = get_json_body()
    raw_query = require_non_empty_str(data, "query", max_len=2000)
    query = sanitize_prompt_text(raw_query, field="query")

    domain = ""
    if data.get("domain"):
        domain = validate_choice(data.get("domain"), config.LEGAL_DOMAINS, "domain")
    jurisdiction = (data.get("jurisdiction") or "").strip()[:100]
    synthesize = validate_bool(data["synthesize"], "synthesize") if "synthesize" in data else False

    sources = _retrieve_knowledge(domain, jurisdiction, db, query_text=query)
    brief = None
    if synthesize:
        try:
            brief = rag_run(
                query,
                jurisdiction or "General",
                domain or "other",
                app=current_app._get_current_object(),
            )
        except WatsonXError as exc:
            logger.warning("WatsonX synthesis failed in /api/research/search: %s", exc)
            return jsonify({"error": "AI service temporarily unavailable"}), 502

    return jsonify({
        "query": query,
        "domain": domain or None,
        "jurisdiction": jurisdiction or None,
        "sources": sources,
        "total_sources": len(sources),
        "brief": brief,
    })


@research_bp.route("/verify-citations", methods=["POST"])
@login_required
def verify_research_citations():
    """Verify statutory/case citations in legal text against provided or KB sources."""
    data = get_json_body()
    text = require_non_empty_str(data, "text", max_len=20000)

    sources = data.get("sources")
    if sources is not None and not isinstance(sources, list):
        return jsonify({"error": "sources must be a list of source objects", "code": "VALIDATION_ERROR"}), 400

    if sources is None:
        query = (data.get("query") or "").strip()[:1000]
        domain = ""
        if data.get("domain"):
            domain = validate_choice(data.get("domain"), config.LEGAL_DOMAINS, "domain")
        jurisdiction = (data.get("jurisdiction") or "").strip()[:100]
        if query or domain or jurisdiction:
            sources = _retrieve_knowledge(domain, jurisdiction, db, query_text=query or text[:500])

    result = verify_citations(text, kb_sources=sources)
    return jsonify(result)

