"""Shared helpers for Flask route blueprints."""

from flask import current_app, request
from werkzeug.exceptions import BadRequest

from models import Notification, db
from services.session_store import SessionStore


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


def _get_session_store() -> SessionStore:
    store = current_app.extensions.get("session_store")
    if store is None:
        store = SessionStore()
        current_app.extensions["session_store"] = store
    return store


def get_session_orch(sid: str):
    return _get_session_store().get(sid)


def set_session_orch(sid: str, orch) -> None:
    _get_session_store().set(sid, orch)


def pop_session_orch(sid: str) -> None:
    _get_session_store().delete(sid)


def active_session_count() -> int:
    return _get_session_store().count()
