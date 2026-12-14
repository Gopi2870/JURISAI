"""Tests for PR #70: Phase 7 cross-feature advanced workflow integration tests."""

import io
import zipfile
from unittest.mock import patch


def test_phase7_advanced_user_journey_end_to_end(client, auth_headers):
    # 1. Configure user preferences & check i18n endpoint
    assert (
        client.patch(
            "/api/auth/preferences",
            headers=auth_headers,
            json={"preferred_language": "French", "default_country": "UK"},
        ).status_code == 200
    )
    assert "French" in client.get("/api/templates/languages").get_json()["disclaimers"]

    # 2. Fetch intake template & calculate limitation window
    tpl = client.get("/api/templates/intake/employment", headers=auth_headers).get_json()["template"]
    assert tpl["questions"]
    lim = client.post(
        "/api/tools/limitation-check",
        headers=auth_headers,
        json={
            "domain": "employment",
            "jurisdiction": "UK",
            "incident_date": "2026-06-01",
            "reference_date": "2026-07-01",
        },
    ).get_json()
    assert lim["urgency"] == "warning"

    # 3. Create case, batch upload 2 revisions, compare diffs
    case_id = client.post(
        "/api/cases",
        headers=auth_headers,
        json={"title": "UK Tribunal Claim", "case_type": "employment", "country": "UK", "language": "French"},
    ).get_json()["case"]["id"]

    up = client.post(
        "/api/documents/batch-upload",
        headers=auth_headers,
        data={
            "case_id": case_id,
            "category": "contract",
            "files": [
                (io.BytesIO(b"Notice period: 14 days.\nPay: GBP 3000."), "contract_v1.txt"),
                (io.BytesIO(b"Notice period: 30 days.\nPay: GBP 3000."), "contract_v2.txt"),
            ],
        },
        content_type="multipart/form-data",
    )
    doc_ids = [d["id"] for d in up.get_json()["documents"]]
    cmp = client.post(
        "/api/documents/compare",
        headers=auth_headers,
        json={"doc_a_id": doc_ids[0], "doc_b_id": doc_ids[1]},
    ).get_json()["comparison"]
    assert cmp["stats"]["added"] == 1

    # 4. Run draft response in consultation & export DOCX
    intake_json = '```json\n{"summary": "Dismissal notice breach", "domain": "employment", "jurisdiction": "UK"}\n```'
    with patch(
        "watsonx_client.chat",
        side_effect=[
            intake_json,
            "Research UK law",
            "Advice UK",
            '{"compliance_status": "non_compliant", "compliance_score": 45}',
            "# Mise en Demeure\nReclamation salariale.",
        ],
    ):
        client.post(f"/api/cases/{case_id}/chat", headers=auth_headers, json={"message": "Details ready"})
        client.post(f"/api/cases/{case_id}/chat", headers=auth_headers, json={"message": "demand letter"})

    docx = client.get(f"/api/cases/{case_id}/draft/export?format=docx", headers=auth_headers)
    assert docx.status_code == 200 and docx.data.startswith(b"PK")

    # 5. Match UK Legal Aid resources, download ZIP binder, verify dashboard insights
    res = client.get(f"/api/resources/match/{case_id}", headers=auth_headers).get_json()
    assert any("ACAS" in r["name"] or "Citizens Advice" in r["name"] for r in res["resources"])

    binder = client.get(f"/api/cases/{case_id}/binder", headers=auth_headers)
    with zipfile.ZipFile(io.BytesIO(binder.data)) as zf:
        assert "draft_document.txt" in zf.namelist()

    insights = client.get("/api/dashboard/insights", headers=auth_headers).get_json()
    assert insights["total_cases"] == 1
    assert insights["avg_compliance_score"] == 45.0
