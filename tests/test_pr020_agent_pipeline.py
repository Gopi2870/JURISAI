"""Tests for PR #20: agent_pipeline service layer."""

from unittest.mock import patch

from models import Case, db
from services.agent_pipeline import generate_case_report, process_case_message


def test_agent_pipeline_process_and_report_generation(app, client, auth_headers, tmp_path):
    create = client.post(
        "/api/cases",
        headers=auth_headers,
        json={"title": "Pipeline Case", "case_type": "housing", "country": "US"},
    )
    case_id = create.get_json()["case"]["id"]
    uid = client.get("/api/auth/me", headers=auth_headers).get_json()["user"]["id"]

    intake_json = (
        "Done.\n```json\n"
        '{"domain": "housing", "jurisdiction": "US", "summary": "Security deposit withheld", '
        '"urgency": "medium", "key_facts": ["Moved out cleanly"]}\n```'
    )
    with app.app_context():
        case = db.session.get(Case, case_id)
        with patch("watsonx_client.chat", return_value=intake_json), patch(
            "agents.rag_agent.run", return_value="## Applicable Law\nState Tenant Act"
        ), patch(
            "agents.advice_agent.run", return_value="## Your Legal Position\nSend demand letter"
        ), patch(
            "agents.compliance_agent.run", return_value={"overall_status": "compliant", "checks": []}
        ):
            res = process_case_message(case, uid, "Landlord kept my deposit", app)
        assert res["stage"] == "document_choice"

        with patch(
            "agents.report_generator.watsonx_client.chat",
            return_value="## Executive Summary\nTenant deposit dispute.",
        ):
            report, text, pdf_ok = generate_case_report(case, uid, "Test Citizen", str(tmp_path))
        assert pdf_ok is True
        assert "Tenant deposit dispute" in text
        assert report.file_path is not None
