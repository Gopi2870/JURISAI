"""Shared helpers for Flask route blueprints."""

import threading
from flask import current_app, request
from werkzeug.exceptions import BadRequest

from models import Notification, db


class InvalidJSONError(BadRequest):
    """Raised when a request body contains malformed or non-object JSON."""


def get_json_body() -> dict:
    """Safely parse a JSON object from the current request body."""
    if not request.data or not request.data.strip():
        return {}
    try:
        payload = request.get_json(force=True)
    except BadRequest as exc:
        raise InvalidJSONError("Invalid JSON body") from exc
    if payload is None:
        return {}
    if not isinstance(payload, dict):
        raise InvalidJSONError("JSON object expected")
    return payload


def notify_user(user_id: str, title: str, message: str, notif_type: str = "info", link: str | None = None) -> None:
    """Persist an in-app notification for a user."""
    notif = Notification(
        user_id=user_id,
        title=title,
        message=message,
        notif_type=notif_type,
        link=link,
    )
    db.session.add(notif)
    db.session.commit()


def _session_store() -> tuple[dict, threading.Lock]:
    sessions = current_app.extensions.setdefault("sessions", {})
    lock = current_app.extensions.setdefault("sessions_lock", threading.Lock())
    return sessions, lock


def get_session_orch(sid: str):
    sessions, lock = _session_store()
    with lock:
        return sessions.get(sid)


def set_session_orch(sid: str, orch) -> None:
    sessions, lock = _session_store()
    with lock:
        sessions[sid] = orch


def pop_session_orch(sid: str) -> None:
    sessions, lock = _session_store()
    with lock:
        sessions.pop(sid, None)


def active_session_count() -> int:
    sessions, lock = _session_store()
    with lock:
        return len(sessions)
