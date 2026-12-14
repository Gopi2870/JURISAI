"""Tests for PR #19: structured logging and X-Request-ID tracing."""

import json
import logging

from app import create_app
from logging_config import StructuredJsonFormatter, sanitize_request_id


def test_request_id_generated_and_propagated(client):
    r1 = client.get("/api/health")
    assert r1.status_code == 200
    assert "X-Request-ID" in r1.headers
    assert len(r1.headers["X-Request-ID"]) >= 8

    r2 = client.get("/api/health", headers={"X-Request-ID": "trace-abc-123"})
    assert r2.headers["X-Request-ID"] == "trace-abc-123"

    # Invalid characters get replaced cleanly
    r3 = client.get("/api/health", headers={"X-Request-ID": "bad header/value!@#"})
    assert r3.headers["X-Request-ID"] != "bad header/value!@#"


def test_structured_json_formatter_and_idempotent_handlers(tmp_path):
    fmt = StructuredJsonFormatter()
    rec = logging.LogRecord("test", logging.INFO, __file__, 10, "hello %s", ("world",), None)
    rec.request_id = "req-42"
    parsed = json.loads(fmt.format(rec))
    assert parsed["message"] == "hello world"
    assert parsed["request_id"] == "req-42"

    assert sanitize_request_id("ok-id_1") == "ok-id_1"
    assert sanitize_request_id("bad/slash") != "bad/slash"

    db_file = tmp_path / "h.db"
    create_app("testing", {"SQLALCHEMY_DATABASE_URI": f"sqlite:///{db_file}"})
    before = len(logging.getLogger().handlers)
    create_app("testing", {"SQLALCHEMY_DATABASE_URI": f"sqlite:///{db_file}"})
    after = len(logging.getLogger().handlers)
    assert before == after
