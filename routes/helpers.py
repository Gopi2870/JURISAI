"""Shared helpers for Flask route blueprints."""

from flask import current_app, request
from werkzeug.exceptions import BadRequest

from services.notification_service import create_notification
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
    create_notification(user_id, title, message, notif_type=notif_type, link=link)


def paginate_and_sort(
    query,
    sort_columns: dict,
    default_sort: str,
    default_order: str = "desc",
    default_per_page: int = 50,
    max_per_page: int = 100,
):
    """Apply allow-listed sorting and 1-indexed pagination to a SQLAlchemy query."""
    sort_by = (request.args.get("sort_by") or default_sort).strip().lower()
    if sort_by not in sort_columns:
        sort_by = default_sort

    order = (request.args.get("order") or default_order).strip().lower()
    if order not in ("asc", "desc"):
        order = default_order

    col = sort_columns[sort_by]
    ordered_query = query.order_by(col.asc() if order == "asc" else col.desc())

    raw_page = request.args.get("page")
    raw_per_page = request.args.get("per_page")
    try:
        page = max(1, int(raw_page)) if raw_page is not None else 1
    except (TypeError, ValueError):
        page = 1
    try:
        per_page = int(raw_per_page) if raw_per_page is not None else default_per_page
    except (TypeError, ValueError):
        per_page = default_per_page
    per_page = max(1, min(per_page, max_per_page))

    total = ordered_query.count()
    pages = ((total + per_page - 1) // per_page) if total else 0
    items = ordered_query.offset((page - 1) * per_page).limit(per_page).all()
    meta = {
        "page": page,
        "per_page": per_page,
        "total": total,
        "pages": pages,
        "has_next": page < pages,
        "has_prev": page > 1 and pages > 0,
        "sort_by": sort_by,
        "order": order,
    }
    return items, meta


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
