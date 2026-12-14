"""Tests for PR #14: Documents Blueprint extraction and full document workflow."""

import io
from unittest.mock import patch


def test_documents_blueprint_registered_and_crud(app, client, auth_headers):
    assert "documents" in app.blueprints

    up = client.post(
        "/api/documents/upload",
        headers=auth_headers,
        data={
            "file": (
                io.BytesIO(b"Employment agreement with non-compete and 30 day notice clause. " * 3),
                "contract.txt",
            ),
            "category": "contract",
        },
        content_type="multipart/form-data",
    )
    assert up.status_code == 201
    doc_id = up.get_json()["document"]["id"]

    listed = client.get("/api/documents?category=contract", headers=auth_headers)
    assert listed.status_code == 200
    assert len(listed.get_json()["documents"]) == 1

    with patch(
        "watsonx_client.chat",
        return_value='```json\n{"clauses": [], "risk_score": "low", "risk_score_numeric": 20, "summary": "OK", "flags": []}\n```',
    ):
        analysed = client.post(f"/api/documents/{doc_id}/analyse", headers=auth_headers)
    assert analysed.status_code == 200
    assert analysed.get_json()["analysis"]["risk_score"] == "low"

    deleted = client.delete(f"/api/documents/{doc_id}", headers=auth_headers)
    assert deleted.status_code == 200
