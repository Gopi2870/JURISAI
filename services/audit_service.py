"""Structured security & admin audit-trail logging service."""

import json
import logging

from flask import has_request_context, request

from models import AuditLog, db

logger = logging.getLogger(__name__)


def _client_ip() -> str | None:
    if not has_request_context():
        return None
    xff = request.headers.get("X-Forwarded-For", "")
    if xff:
        return xff.split(",")[0].strip()[:64]
    return (request.remote_addr or "")[:64] or None


def record_audit_event(
    action: str,
    user_id: str | None = None,
    resource_type: str | None = None,
    resource_id: str | None = None,
    details: dict | None = None,
    commit: bool = True,
) -> AuditLog | None:
    """Persist an immutable AuditLog entry; failures are logged without breaking callers."""
    try:
        entry = AuditLog(
            user_id=user_id,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            ip_address=_client_ip(),
            details=json.dumps(details) if details is not None else None,
        )
        db.session.add(entry)
        if commit:
            db.session.commit()
        return entry
    except Exception as exc:
        logger.warning("Failed to persist audit event %s: %s", action, exc)
        return None
