"""Tests for PR #76: Legal Triage, Urgency Scoring, and Escalation Engine."""

import json

from agents.triage_agent import triage_issue


def test_triage_heuristic_classification_and_escalation():
    housing = triage_issue(
        "My landlord served an eviction notice and threatened to lock me out tomorrow without returning security deposit.",
        jurisdiction="California",
    )
    assert housing["domain"] == "housing"
    assert housing["urgency"] == "high"
    assert housing["needs_lawyer_escalation"] is True
    assert housing["recommended_documents"]

    consumer = triage_issue("Merchant refused refund for a defective laptop still under warranty.")
    assert consumer["domain"] == "consumer"
    assert consumer["urgency"] in ("low", "medium")
    assert consumer["complexity_tier"] in ("simple", "moderate")


def test_triage_endpoint_with_optional_ai(client, auth_headers, monkeypatch):
    monkeypatch.setattr(
        "agents.triage_agent.chat",
        lambda *_args, **_kwargs: json.dumps({
            "domain": "employment",
            "urgency": "high",
            "needs_lawyer_escalation": True,
            "summary": "Wrongful termination with unpaid severance.",
        }),
    )

    resp = client.post(
        "/api/cases/triage",
        headers=auth_headers,
        data=json.dumps({
            "description": "Fired today without severance or unpaid salary for two months.",
            "jurisdiction": "India",
            "use_ai": True,
        }),
        content_type="application/json",
    )
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["domain"] == "employment"
    assert body["urgency"] == "high"
    assert body["source"] == "hybrid_ai"
    assert body["ai_summary"]
