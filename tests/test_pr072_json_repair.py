"""Tests for PR #72: Structured JSON repair and retry-based schema recovery."""

from unittest.mock import patch

from agents.compliance_agent import run as compliance_run
from services.json_repair import parse_structured_json, repair_json_syntax


def test_local_json_syntax_repair_trailing_commas_and_single_quotes():
    malformed = "Here is the assessment: {'compliance_score': 82, 'checks': [{'id': 1,},],}"
    repaired = repair_json_syntax(malformed)
    assert repaired is not None
    assert repaired["compliance_score"] == 82
    assert repaired["checks"] == [{"id": 1}]


def test_parse_structured_json_retries_via_repair_fn_and_compliance_agent():
    called = []

    def _repair(bad_text, missing):
        called.append(missing)
        return '{"overall_status": "compliant", "compliance_score": 91}'

    out = parse_structured_json(
        "corrupted not json",
        required_keys=("overall_status", "compliance_score"),
        defaults={"applicable_laws": []},
        repair_fn=_repair,
    )
    assert out["compliance_score"] == 91
    assert out["applicable_laws"] == []
    assert len(called) == 1

    # Compliance agent recovers when first LLM response is malformed
    with patch(
        "watsonx_client.chat",
        side_effect=[
            "Non-JSON prose answer about labour rules.",
            '{"overall_status": "partial", "compliance_score": 60, "applicable_laws": ["Wages Act"]}',
        ],
    ):
        res = compliance_run("Overtime unpaid", "India", "employment")
    assert res["compliance_score"] == 60
    assert res["checks"] == []
