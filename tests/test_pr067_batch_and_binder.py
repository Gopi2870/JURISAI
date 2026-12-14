"""Tests for PR #67: Batch document upload and Case Evidence Binder ZIP export."""

import io
import zipfile


def test_batch_upload_and_case_evidence_binder_zip(client, auth_headers):
    c = client.post(
        "/api/cases",
        headers=auth_headers,
        json={"title": "Binder Case", "case_type": "housing", "description": "Eviction dispute."},
    )
    case_id = c.get_json()["case"]["id"]

    # Batch upload with 2 valid files + 1 invalid file extension
    batch = client.post(
        "/api/documents/batch-upload",
        headers=auth_headers,
        data={
            "case_id": case_id,
            "category": "notice",
            "files": [
                (io.BytesIO(b"Written notice dated May 1."), "notice1.txt"),
                (io.BytesIO(b"%PDF-1.4\n%%EOF"), "lease_scan.pdf"),
                (io.BytesIO(b"MZevil"), "payload.exe"),
            ],
        },
        content_type="multipart/form-data",
    )
    assert batch.status_code == 201
    b_data = batch.get_json()
    assert b_data["uploaded_count"] == 2
    assert len(b_data["errors"]) == 1

    # Export complete evidence binder ZIP
    binder = client.get(f"/api/cases/{case_id}/binder", headers=auth_headers)
    assert binder.status_code == 200
    assert binder.mimetype == "application/zip"

    with zipfile.ZipFile(io.BytesIO(binder.data)) as zf:
        names = zf.namelist()
        assert "case_summary.md" in names
        assert "case_data.json" in names
        assert any("notice1.txt" in n for n in names)
        assert any("lease_scan.pdf" in n for n in names)
