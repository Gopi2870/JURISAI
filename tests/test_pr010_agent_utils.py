"""Tests for PR #10: shared agent JSON extraction utility and agent reuse."""

from unittest.mock import patch

from agents import compliance_agent, contract_review_agent, intake_agent
from agents.utils import extract_json_block


def test_extract_json_block_fenced_and_unfenced():
    assert extract_json_block("") is None
    assert extract_json_block("plain text without json") is None

    fenced = 'Sure!\n```json\n{"domain": "housing", "urgency": "high"}\n```'
    assert extract_json_block(fenced) == {"domain": "housing", "urgency": "high"}

    unfenced = 'Here is the summary:\n{"overall_status": "compliant", "compliance_score": 92}\nDone.'
    assert extract_json_block(unfenced) == {"overall_status": "compliant", "compliance_score": 92}

    invalid_first = '```json\n{bad}\n```\n```json\n{"ok": true}\n```'
    assert extract_json_block(invalid_first) == {"ok": True}


def test_agents_parse_unfenced_json_via_shared_helper():
    with patch(
        "watsonx_client.chat",
        return_value='Result: {"overall_status": "compliant", "compliance_score": 88, "checks": []}',
    ):
        comp = compliance_agent.run("scenario", "UK", "employment")
    assert comp["overall_status"] == "compliant"
    assert comp["compliance_score"] == 88

    with patch(
        "watsonx_client.chat",
        return_value='Review: {"overall_assessment": "fair", "fairness_score": 85, "risky_clauses": []}',
    ):
        cr = contract_review_agent.run("Contract text", "employee", "UK")
    assert cr["overall_assessment"] == "fair"

    with patch(
        "watsonx_client.chat",
        return_value='Intake complete:\n{"domain": "consumer", "summary": "Defective item"}',
    ):
        intake = intake_agent.run("broken laptop", [])
    assert intake["complete"] is True
    assert intake["intake"]["domain"] == "consumer"
