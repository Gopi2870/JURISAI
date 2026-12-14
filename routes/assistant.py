"""Conversational Legal Assistant Blueprint (/api/assistant/*)."""

import json
import logging
from datetime import datetime, timezone
from flask import Blueprint, g, jsonify

from auth import login_required
from models import AssistantThread, db
from routes.helpers import get_json_body, paginate_and_sort
from services.safety_guard import sanitize_prompt_text
from services.streaming import build_sse_response, format_sse, iter_text_chunks
from utils.validators import require_non_empty_str
from watsonx_client import WatsonXError

logger = logging.getLogger(__name__)

assistant_bp = Blueprint("assistant", __name__, url_prefix="/api/assistant")


def _sanitize_chat_messages(messages: list) -> list:
    sanitized = []
    for msg in messages:
        if isinstance(msg, dict) and isinstance(msg.get("content"), str):
            item = dict(msg)
            item["content"] = sanitize_prompt_text(item["content"], field="messages")
            sanitized.append(item)
        else:
            sanitized.append(msg)
    return sanitized


@assistant_bp.route("/chat", methods=["POST"])
@login_required
def assistant_chat():
    data = get_json_body()
    messages = data.get("messages", [])
    context = data.get("context", {})

    if not messages or not isinstance(messages, list):
        return jsonify({"error": "messages list required"}), 400

    sanitized_messages = _sanitize_chat_messages(messages)
    from agents.legal_assistant_agent import chat as assistant_chat_fn

    try:
        reply = assistant_chat_fn(sanitized_messages, context if isinstance(context, dict) else {})
        return jsonify({"reply": reply})
    except WatsonXError as exc:
        logger.warning("WatsonX error in assistant_chat: %s", exc)
        return jsonify({"error": "AI service temporarily unavailable"}), 502


@assistant_bp.route("/chat/stream", methods=["POST"])
@login_required
def assistant_chat_stream():
    """Stream legal assistant reply chunks over Server-Sent Events (SSE)."""
    data = get_json_body()
    messages = data.get("messages", [])
    context = data.get("context", {})

    if not messages or not isinstance(messages, list):
        return jsonify({"error": "messages list required"}), 400

    sanitized_messages = _sanitize_chat_messages(messages)
    ctx_dict = context if isinstance(context, dict) else {}
    from agents.legal_assistant_agent import chat as assistant_chat_fn

    def _generate():
        yield format_sse("start", {"status": "streaming"})
        try:
            reply = assistant_chat_fn(sanitized_messages, ctx_dict)
        except WatsonXError as exc:
            logger.warning("WatsonX error in assistant_chat_stream: %s", exc)
            yield format_sse("error", {"error": "AI service temporarily unavailable"})
            return

        for chunk in iter_text_chunks(reply, chunk_size=48):
            yield format_sse("chunk", {"delta": chunk})
        yield format_sse("done", {"reply": reply})

    return build_sse_response(_generate())


@assistant_bp.route("/threads", methods=["GET"])
@login_required
def list_threads():
    query = AssistantThread.query.filter_by(user_id=g.current_user.id)
    threads, meta = paginate_and_sort(
        query,
        sort_columns={"updated_at": AssistantThread.updated_at, "created_at": AssistantThread.created_at},
        default_sort="updated_at",
    )
    return jsonify({
        "threads": [t.to_dict(include_messages=False) for t in threads],
        "pagination": meta,
        "total": meta["total"],
        "page": meta["page"],
        "per_page": meta["per_page"],
        "pages": meta["pages"],
    })


@assistant_bp.route("/threads", methods=["POST"])
@login_required
def create_thread():
    data = get_json_body()
    title = (data.get("title") or "").strip()[:255] or "Legal Assistant Chat"
    context = data.get("context") if isinstance(data.get("context"), dict) else {}

    thread = AssistantThread(
        user_id=g.current_user.id,
        title=title,
        context=json.dumps(context),
        messages=json.dumps([]),
    )
    db.session.add(thread)
    db.session.commit()
    return jsonify({"thread": thread.to_dict()}), 201


@assistant_bp.route("/threads/<thread_id>", methods=["GET"])
@login_required
def get_thread(thread_id):
    thread = AssistantThread.query.filter_by(id=thread_id, user_id=g.current_user.id).first_or_404()
    return jsonify({"thread": thread.to_dict()})


@assistant_bp.route("/threads/<thread_id>/messages", methods=["POST"])
@login_required
def post_thread_message(thread_id):
    thread = AssistantThread.query.filter_by(id=thread_id, user_id=g.current_user.id).first_or_404()
    data = get_json_body()
    raw_msg = require_non_empty_str(data, "message", max_len=10000)
    message = sanitize_prompt_text(raw_msg, field="message")

    history = json.loads(thread.messages) if thread.messages else []
    history.append({
        "role": "user",
        "content": message,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    })
    ctx = json.loads(thread.context) if thread.context else {}

    from agents.legal_assistant_agent import chat as assistant_chat_fn

    try:
        reply = assistant_chat_fn([{"role": m["role"], "content": m["content"]} for m in history], ctx)
    except WatsonXError as exc:
        logger.warning("WatsonX error in thread %s: %s", thread_id, exc)
        return jsonify({"error": "AI service temporarily unavailable"}), 502

    history.append({
        "role": "assistant",
        "content": reply,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    })
    thread.messages = json.dumps(history)
    if thread.title == "Legal Assistant Chat":
        thread.title = message[:60]
    thread.updated_at = datetime.now(timezone.utc)
    db.session.commit()
    return jsonify({"reply": reply, "thread": thread.to_dict()})


@assistant_bp.route("/threads/<thread_id>", methods=["DELETE"])
@login_required
def delete_thread(thread_id):
    thread = AssistantThread.query.filter_by(id=thread_id, user_id=g.current_user.id).first_or_404()
    db.session.delete(thread)
    db.session.commit()
    return jsonify({"deleted": thread_id})
