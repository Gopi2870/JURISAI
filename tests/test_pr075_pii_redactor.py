"""Tests for PR #75: PII Detection and Reversible Redaction Engine."""

import json

from services.pii_redactor import detect_pii, redact_pii, restore_pii
from services.safety_guard import sanitize_and_redact


def test_detect_redact_and_restore_pii_roundtrip():
    sample = (
        "Client Priya (priya.rao@example.com, +91-9876543210) shared "
        "PAN ABCDE1234F and SSN 123-45-6789."
    )
    detected = detect_pii(sample)
    types = {d["type"] for d in detected}
    assert {"EMAIL", "PHONE", "PAN", "SSN"} <= types

    token_result = redact_pii(sample, mode="token")
    assert "priya.rao@example.com" not in token_result["redacted_text"]
    assert "123-45-6789" not in token_result["redacted_text"]
    assert "ABCDE1234F" not in token_result["redacted_text"]
    assert token_result["total_redacted"] >= 4
    assert restore_pii(token_result["redacted_text"], token_result["mapping"]) == sample

    mask_result = redact_pii(sample, mode="mask")
    assert "***@example.com" in mask_result["redacted_text"]
    assert "6789" in mask_result["redacted_text"]

    sanitized, meta = sanitize_and_redact(sample, redact_pii_flag=True)
    assert meta["total_redacted"] >= 4
    assert "priya.rao@example.com" not in sanitized


def test_redact_pii_endpoint(client, auth_headers):
    resp = client.post(
        "/api/tools/redact-pii",
        headers=auth_headers,
        data=json.dumps({
            "text": "Send agreement to alice@firm.org or call 415-555-0199.",
            "mode": "label",
            "entity_types": ["EMAIL", "PHONE"],
        }),
        content_type="application/json",
    )
    assert resp.status_code == 200
    body = resp.get_json()
    assert "[REDACTED_EMAIL]" in body["redacted_text"]
    assert "[REDACTED_PHONE]" in body["redacted_text"]
    assert body["counts"] == {"EMAIL": 1, "PHONE": 1}

    bad = client.post(
        "/api/tools/redact-pii",
        headers=auth_headers,
        data=json.dumps({"text": "Hello", "mode": "invalid"}),
        content_type="application/json",
    )
    assert bad.status_code == 400
