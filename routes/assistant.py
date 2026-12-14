"""Conversational Legal Assistant Blueprint (/api/assistant/*)."""

import logging
from flask import Blueprint, jsonify

from auth import login_required
from routes.helpers import get_json_body
from watsonx_client import WatsonXError

logger = logging.getLogger(__name__)

assistant_bp = Blueprint("assistant", __name__, url_prefix="/api/assistant")


@assistant_bp.route("/chat", methods=["POST"])
@login_required
def assistant_chat():
    data = get_json_body()
    messages = data.get("messages", [])
    context = data.get("context", {})

    if not messages or not isinstance(messages, list):
        return jsonify({"error": "messages list required"}), 400

    from agents.legal_assistant_agent import chat as assistant_chat_fn

    try:
        reply = assistant_chat_fn(messages, context if isinstance(context, dict) else {})
        return jsonify({"reply": reply})
    except WatsonXError as exc:
        logger.warning("WatsonX error in assistant_chat: %s", exc)
        return jsonify({"error": "AI service temporarily unavailable"}), 502
