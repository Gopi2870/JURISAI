"""Tests for PR #77: Multi-Agent Explainability Trace & Confidence Metrics."""

import json

from models import Case, db


def test_multi_agent_trace_recorded_and_exposed(client, auth_headers, monkeypatch):
    def fake_chat(*_args, **_kwargs):
        return (
            "Intake complete.\n```json\n"
            '{"domain": "employment", "jurisdiction": "India, Karnataka", '
            '"summary": "Unpaid salary for 2 months.", "urgency": "high"}'
            "\n```"
        )

    monkeypatch.setattr("watsonx_client.chat", fake_chat)
    monkeypatch.setattr("agents.rag_agent.run", lambda *_a, **_kw: "Section 5 Payment of Wages Act")
    monkeypatch.setattr("agents.advice_agent.run", lambda *_a, **_kw: "Issue written wage demand.")
    monkeypatch.setattr("agents.compliance_agent.run", lambda *_a, **_kw: {"risk_level": "medium", "issues": []})

    create_resp = client.post(
        "/api/cases",
        headers=auth_headers,
        data=json.dumps({
            "title": "Wage Arrears Case",
            "case_type": "employment",
            "country": "India",
            "state": "Karnataka",
            "description": "Employer withheld two months of wages.",
        }),
        content_type="application/json",
    )
    assert create_resp.status_code == 201
    case_id = create_resp.get_json()["case"]["id"]

    chat_resp = client.post(
        f"/api/cases/{case_id}/chat",
        headers=auth_headers,
        data=json.dumps({"message": "Please analyze my unpaid wages case."}),
        content_type="application/json",
    )
    assert chat_resp.status_code == 200

    trace_resp = client.get(f"/api/cases/{case_id}/trace", headers=auth_headers)
    assert trace_resp.status_code == 200
    body = trace_resp.get_json()
    assert body["case_id"] == case_id
    assert body["total_steps"] >= 4
    agents_ran = [s["agent"] for s in body["steps"]]
    assert agents_ran[:4] == ["intake_agent", "rag_agent", "advice_agent", "compliance_agent"]
    assert 0.0 < body["average_confidence"] <= 1.0

    # Verify DB persistence via Case model
    with client.application.app_context():
        persisted = db.session.get(Case, case_id)
        assert persisted.agent_trace is not None
        assert len(persisted.to_dict(brief=False)["agent_trace"]) >= 4
