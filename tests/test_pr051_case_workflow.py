"""Tests for PR #51: Case workflow stage state machine and /api/cases/<id>/advance."""

import pytest

from services.case_workflow import next_stage_for, validate_stage_transition
from utils.validators import ValidationError


def test_stage_transition_state_machine():
    assert next_stage_for("consultation_form") == "intake"
    assert next_stage_for("complete") is None
    assert validate_stage_transition("consultation_form", "intake") == "intake"
    assert validate_stage_transition("advice", "document_choice") == "document_choice"

    with pytest.raises(ValidationError) as exc_info:
        validate_stage_transition("consultation_form", "complete")
    assert exc_info.value.code == "INVALID_STAGE_TRANSITION"


def test_case_advance_and_patch_stage_endpoint(client, auth_headers):
    created = client.post(
        "/api/cases",
        headers=auth_headers,
        json={"title": "Workflow Case", "case_type": "consumer"},
    )
    case_id = created.get_json()["case"]["id"]
    assert created.get_json()["case"]["stage"] == "consultation_form"

    # Illegal direct jump to complete fails
    bad = client.post(f"/api/cases/{case_id}/advance", headers=auth_headers, json={"target_stage": "complete"})
    assert bad.status_code == 400
    assert bad.get_json()["code"] == "INVALID_STAGE_TRANSITION"

    # Default sequential advance moves consultation_form -> intake
    step1 = client.post(f"/api/cases/{case_id}/advance", headers=auth_headers, json={})
    assert step1.status_code == 200
    assert step1.get_json()["previous_stage"] == "consultation_form"
    assert step1.get_json()["stage"] == "intake"

    # PATCH with valid transition intake -> document_choice -> advance -> complete
    p1 = client.patch(f"/api/cases/{case_id}", headers=auth_headers, json={"stage": "document_choice"})
    assert p1.status_code == 200
    assert p1.get_json()["case"]["stage"] == "document_choice"

    step_done = client.post(f"/api/cases/{case_id}/advance", headers=auth_headers, json={})
    assert step_done.status_code == 200
    assert step_done.get_json()["case"]["status"] == "complete"
