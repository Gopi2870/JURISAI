"""Tests for PR #60: Full end-to-end JURISAI consultation lifecycle integration test."""

import io
import json
from unittest.mock import patch


def test_full_end_to_end_consultation_lifecycle(client, admin_headers):
    # 1. Seed starter Legal Knowledge Base
    seed_resp = client.post("/api/admin/knowledge/seed", headers=admin_headers)
    assert seed_resp.status_code == 200
    assert seed_resp.get_json()["total"] >= 10

    # 2. Citizen signs up and uploads evidence document
    signup = client.post(
        "/api/auth/signup",
        json={
            "email": "e2e_client@example.com",
            "password": "Password123!",
            "full_name": "E2E Citizen",
            "role": "citizen",
        },
    )
    assert signup.status_code == 201
    c_headers = {"Authorization": f"Bearer {signup.get_json()['token']}"}

    upload = client.post(
        "/api/documents/upload",
        headers=c_headers,
        data={
            "file": (io.BytesIO(b"Employer withheld 45 hours overtime pay in April."), "payslip.txt"),
            "category": "payslip",
        },
        content_type="multipart/form-data",
    )
    assert upload.status_code == 201
    doc_id = upload.get_json()["document"]["id"]

    # 3. Citizen opens case & links evidence document
    c_resp = client.post(
        "/api/cases",
        headers=c_headers,
        json={
            "title": "Unpaid Overtime Claim",
            "case_type": "employment",
            "country": "India",
            "state": "Karnataka",
            "urgency": "high",
            "description": "Missing overtime wages for April.",
        },
    )
    assert c_resp.status_code == 201
    case_id = c_resp.get_json()["case"]["id"]

    link_resp = client.patch(
        f"/api/documents/{doc_id}",
        headers=c_headers,
        json={"case_id": case_id},
    )
    assert link_resp.status_code == 200
    assert link_resp.get_json()["document"]["case_id"] == case_id

    # 4. Complete consultation intake -> analysis -> document drafting
    intake_json = '```json\n{"summary": "45 hours unpaid overtime", "domain": "employment", "jurisdiction": "India"}\n```'
    compliance_payload = {"compliance_status": "non_compliant", "compliance_score": 40, "applicable_laws": ["Wages Act"]}

    with (
        patch("watsonx_client.chat", side_effect=[
            f"Summary gathered.\n{intake_json}",
            "## Applicable Law & Statutes\nOvertime wages required at 2x rate.",
            "## Action Plan\nSend demand notice to employer.",
            json.dumps(compliance_payload),
            "FORMAL DEMAND LETTER\nDear Employer, remit overtime wages within 14 days.",
            "## Executive Summary\nEmployer owes overtime compensation.",
        ]),
    ):
        turn1 = client.post(
            f"/api/cases/{case_id}/chat",
            headers=c_headers,
            json={"message": "I worked 45 overtime hours in April and was not paid."},
        )
        assert turn1.status_code == 200
        assert turn1.get_json()["stage"] == "document_choice"

        turn2 = client.post(
            f"/api/cases/{case_id}/chat",
            headers=c_headers,
            json={"message": "demand letter"},
        )
        assert turn2.status_code == 200
        t2_data = turn2.get_json()
        assert t2_data["complete"] is True
        assert "FORMAL DEMAND LETTER" in t2_data["outputs"]["document"]

        # 5. Add CaseNote & CaseDeadline
        assert (
            client.post(f"/api/cases/{case_id}/notes", headers=c_headers, json={"content": "Sent HR email."})
            .status_code == 201
        )
        assert (
            client.post(
                f"/api/cases/{case_id}/deadlines",
                headers=c_headers,
                json={"title": "Notice Expiry", "due_date": "2027-03-01T10:00:00Z", "priority": "high"},
            ).status_code == 201
        )

        # 6. Generate & download PDF report
        rep_resp = client.post(f"/api/cases/{case_id}/report", headers=c_headers)
        assert rep_resp.status_code == 201
        rep_data = rep_resp.get_json()
        assert rep_data["pdf_ready"] is True
        rep_id = rep_data["report"]["id"]

    pdf_dl = client.get(f"/api/reports/{rep_id}/download", headers=c_headers)
    assert pdf_dl.status_code == 200
    assert pdf_dl.data.startswith(b"%PDF-")

    # 7. Export complete case package & verify Audit Logs
    exp_md = client.get(f"/api/cases/{case_id}/export?format=md", headers=c_headers)
    assert exp_md.status_code == 200
    assert b"Sent HR email." in exp_md.data
    assert b"payslip.txt" in exp_md.data

    audit_resp = client.get("/api/admin/audit-logs?action=admin.knowledge_seeded", headers=admin_headers)
    assert audit_resp.status_code == 200
    assert audit_resp.get_json()["total"] >= 1
