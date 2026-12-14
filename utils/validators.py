"""Centralized request validation utilities and structured API error helpers."""

import re
from flask import jsonify

_UUID_RE = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")


class ValidationError(Exception):
    """Structured API input validation exception."""

    def __init__(
        self,
        message: str,
        code: str = "VALIDATION_ERROR",
        status: int = 400,
        field: str | None = None,
    ):
        super().__init__(message)
        self.message = message
        self.code = code
        self.status = status
        self.field = field

    def to_response(self):
        return error_response(
            self.message,
            code=self.code,
            status=self.status,
            details={"field": self.field} if self.field else None,
        )


def error_response(message: str, code: str = "BAD_REQUEST", status: int = 400, details: dict | None = None):
    """Build a consistent JSON error response tuple ``(Response, status)``."""
    payload = {"error": message, "code": code}
    if details:
        payload["details"] = details
    return jsonify(payload), status


def require_non_empty_str(data: dict, field: str, max_len: int = 255, message: str | None = None) -> str:
    """Extract and validate a required non-empty string field from *data*."""
    raw = data.get(field)
    if not isinstance(raw, str):
        val = "" if raw is None else str(raw).strip()
    else:
        val = raw.strip()
    if not val:
        raise ValidationError(
            message or f"{field} is required",
            code="MISSING_FIELD",
            field=field,
        )
    if len(val) > max_len:
        raise ValidationError(
            f"{field} exceeds maximum length of {max_len} characters",
            code="FIELD_TOO_LONG",
            field=field,
        )
    return val


def validate_choice(value: str | None, allowed: list[str] | tuple[str, ...], field: str, default: str | None = None) -> str:
    """Validate and normalize a case-insensitive enum/choice value."""
    normalized = (value or default or "").strip().lower() if isinstance(value, str) or value is None else ""
    if normalized not in allowed:
        raise ValidationError(
            f"Invalid {field}. Allowed: {', '.join(allowed)}",
            code=f"INVALID_{field.upper()}",
            field=field,
        )
    return normalized


def validate_bool(value, field: str) -> bool:
    """Ensure *value* is a strict JSON boolean."""
    if not isinstance(value, bool):
        raise ValidationError(
            f"{field} must be a boolean",
            code="INVALID_BOOLEAN",
            field=field,
        )
    return value


def is_valid_uuid(value: str | None) -> bool:
    """Return True if *value* is a canonical UUID string."""
    return bool(isinstance(value, str) and _UUID_RE.match(value.strip()))
