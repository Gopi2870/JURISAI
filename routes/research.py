"""Dedicated Legal Research Search Blueprint (/api/research/*)."""

import logging
from flask import Blueprint, current_app, jsonify

import config
from agents.rag_agent import _retrieve_knowledge, run as rag_run
from auth import login_required
from models import db
from routes.helpers import get_json_body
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
