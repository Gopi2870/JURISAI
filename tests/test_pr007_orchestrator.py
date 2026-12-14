"""Tests for PR #7: orchestrator roundtrip serialization and compliance persistence."""

from unittest.mock import patch

from orchestrator import LegalAidOrchestrator


def test_orchestrator_to_dict_and_from_dict_roundtrip():
    orch = LegalAidOrchestrator()
    orch.set_consultation_context("employment", "UK", "London", "English", "high", "Unfair dismissal")
    orch.stage = "document_choice"
    orch.history = [{"role": "user", "content": "Help"}, {"role": "assistant", "content": "Sure"}]
    orch.intake = {"domain": "employment", "summary": "Dismissed without notice"}
    orch.research = "## Applicable Law\nEmployment Rights Act 1996"
    orch.advice = "## Your Legal Position\nStrong claim"
    orch.compliance = {"overall_status": "non_compliant", "compliance_score": 40, "checks": []}

    restored = LegalAidOrchestrator.from_dict(orch.to_dict())
    assert restored.to_dict() == orch.to_dict()


def test_case_chat_persists_compliance_and_restores_across_sessions(app, client, auth_headers):
    create_resp = client.post(
        "/api/cases",
        headers=auth_headers,
        json={"title": "Unpaid Wages", "case_type": "employment", "country": "UK"},
    )
    assert create_resp.status_code == 201
    case_id = create_resp.get_json()["case"]["id"]

    intake_reply = (
        "Thank you for sharing.\n"
        "```json\n"
        '{"domain": "employment", "jurisdiction": "UK", "summary": "Unpaid wages for 2 months", '
        '"urgency": "high", "key_facts": ["Worked 2 months", "No pay"]}\n'
        "```"
    )
    compliance_result = {
        "overall_status": "non_compliant",
        "compliance_score": 30,
        "checks": [{"requirement": "Timely wages", "status": "FAIL", "explanation": "Unpaid"}],
    }

    with patch("watsonx_client.chat", return_value=intake_reply), patch(
        "agents.rag_agent.run", return_value="## Applicable Law\nERA 1996 s.13"
    ), patch(
        "agents.advice_agent.run", return_value="## Your Legal Position\nFile wage claim"
    ), patch(
        "agents.compliance_agent.run", return_value=compliance_result
    ):
        chat_resp = client.post(
            f"/api/cases/{case_id}/chat",
            headers=auth_headers,
            json={"message": "My employer didn't pay me for 2 months."},
        )

    assert chat_resp.status_code == 200
    assert chat_resp.get_json()["stage"] == "document_choice"

    # Skip document drafting to complete consultation
    finish_resp = client.post(
        f"/api/cases/{case_id}/chat",
        headers=auth_headers,
        json={"message": "no"},
    )
    assert finish_resp.status_code == 200
    body = finish_resp.get_json()
    assert body["complete"] is True
    assert body["outputs"]["compliance"]["compliance_score"] == 30

    # Fetch case via GET and verify compliance is persisted in DB
    get_resp = client.get(f"/api/cases/{case_id}", headers=auth_headers)
    assert get_resp.status_code == 200
    case_data = get_resp.get_json()["case"]
    assert case_data["compliance"]["overall_status"] == "non_compliant"
    assert case_data["compliance"]["compliance_score"] == 30
