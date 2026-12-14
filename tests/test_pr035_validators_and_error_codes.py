"""Tests for PR #35: Centralized validators and structured {error, code} API responses."""

import uuid

from utils.validators import (
    ValidationError,
    is_valid_uuid,
    require_non_empty_str,
    validate_bool,
    validate_choice,
)


def test_validator_helpers():
    assert require_non_empty_str({"title": "  My Case  "}, "title") == "My Case"
    assert validate_choice("CIVIL", ["civil", "criminal"], "case_type") == "civil"
    assert validate_bool(True, "is_active") is True
    assert is_valid_uuid(str(uuid.uuid4())) is True
    assert is_valid_uuid("not-a-uuid") is False

    for fn in (
        lambda: require_non_empty_str({"title": "   "}, "title"),
        lambda: require_non_empty_str({"title": "a" * 300}, "title", max_len=255),
        lambda: validate_choice("space_law", ["civil"], "case_type"),
        lambda: validate_bool("true", "is_active"),
    ):
        try:
            fn()
            raise AssertionError("Expected ValidationError")
        except ValidationError as exc:
            assert exc.status == 400
            assert exc.code


def test_structured_error_codes_in_api_responses(client, auth_headers):
    # ValidationError via cases endpoint returns {error, code, details}
    resp = client.post(
        "/api/cases",
        headers=auth_headers,
        json={"title": "Test", "case_type": "invalid_domain"},
    )
    assert resp.status_code == 400
    body = resp.get_json()
    assert "Invalid case_type" in body["error"]
    assert body["code"] == "INVALID_CASE_TYPE"
    assert body["details"]["field"] == "case_type"

    # Malformed JSON returns INVALID_JSON code
    resp_json = client.post(
        "/api/cases",
        headers={**auth_headers, "Content-Type": "application/json"},
        data="{broken",
    )
    assert resp_json.status_code == 400
    assert resp_json.get_json()["code"] == "INVALID_JSON"

    # 404 on /api/* returns HTTP_404 code
    resp_404 = client.get("/api/cases/nonexistent-id", headers=auth_headers)
    assert resp_404.status_code == 404
    assert resp_404.get_json()["code"] == "HTTP_404"
