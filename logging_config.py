"""Structured logging and Flask request ID tracing."""

import json
import logging
import re
import time
import uuid
from datetime import datetime, timezone
from flask import Flask, g, has_request_context, request

_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
_HANDLER_MARKER = "_jurisai_configured"


class RequestIdFilter(logging.Filter):
    """Attach the active Flask request_id (or '-') to every log record."""

    def filter(self, record: logging.LogRecord) -> bool:
        if has_request_context():
            record.request_id = getattr(g, "request_id", "-")
        else:
            record.request_id = "-"
        return True


class StructuredJsonFormatter(logging.Formatter):
    """Render log records as single-line JSON for log aggregators."""

    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "request_id": getattr(record, "request_id", "-"),
            "message": record.getMessage(),
        }
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload)


def sanitize_request_id(raw_id: str | None) -> str:
    """Return a validated incoming request ID or a newly generated UUID4."""
    if raw_id and _REQUEST_ID_RE.match(raw_id.strip()):
        return raw_id.strip()
    return str(uuid.uuid4())


def configure_logging(app: Flask) -> None:
    """Configure root logging and request lifecycle tracing on a Flask app."""
    root = logging.getLogger()
    env = str(app.config.get("APP_ENV", "production")).lower()
    level = logging.DEBUG if app.config.get("DEBUG") else logging.INFO
    root.setLevel(level)

    if not any(getattr(h, _HANDLER_MARKER, False) for h in root.handlers):
        handler = logging.StreamHandler()
        setattr(handler, _HANDLER_MARKER, True)
        handler.addFilter(RequestIdFilter())
        if env == "production" and not app.config.get("TESTING"):
            handler.setFormatter(StructuredJsonFormatter())
        else:
            handler.setFormatter(
                logging.Formatter("%(asctime)s %(levelname)s [%(request_id)s] %(name)s: %(message)s")
            )
        root.addHandler(handler)

    req_logger = logging.getLogger("jurisai.http")

    @app.before_request
    def _assign_request_id():
        g.request_id = sanitize_request_id(request.headers.get("X-Request-ID"))
        g._req_started = time.monotonic()

    @app.after_request
    def _log_and_attach_request_id(response):
        req_id = getattr(g, "request_id", None) or sanitize_request_id(None)
        response.headers["X-Request-ID"] = req_id
        started = getattr(g, "_req_started", None)
        elapsed_ms = round((time.monotonic() - started) * 1000, 2) if started is not None else 0.0
        req_logger.info("%s %s -> %s (%.2fms)", request.method, request.path, response.status_code, elapsed_ms)
        return response
