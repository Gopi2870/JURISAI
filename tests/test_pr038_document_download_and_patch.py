"""Tests for PR #38: Document download and PATCH case-linking/metadata updates."""

import io


def test_document_download_and_patch(client, auth_headers, admin_headers):
    # Upload sample text file
    upload_resp = client.post(
        "/api/documents/upload",
        headers=auth_headers,
        data={"file": (io.BytesIO(b"Employment agreement body"), "contract_v1.txt"), "category": "contract"},
        content_type="multipart/form-data",
    )
    assert upload_resp.status_code == 201
    doc_id = upload_resp.get_json()["document"]["id"]

    # Download file succeeds for owner and returns original content & attachment header
    dl_resp = client.get(f"/api/documents/{doc_id}/download", headers=auth_headers)
    assert dl_resp.status_code == 200
    assert b"Employment agreement body" in dl_resp.data
    assert "contract_v1.txt" in dl_resp.headers.get("Content-Disposition", "")

    # Another user gets 404 on download
    assert client.get(f"/api/documents/{doc_id}/download", headers=admin_headers).status_code == 404

    # Create owned case and link document via PATCH
    case_resp = client.post(
        "/api/cases",
        headers=auth_headers,
        json={"title": "Contract Dispute", "case_type": "employment"},
    )
    assert case_resp.status_code == 201
    case_id = case_resp.get_json()["case"]["id"]

    # Create case belonging to admin and verify IDOR rejection when citizen tries linking
    admin_case_resp = client.post(
        "/api/cases",
        headers=admin_headers,
        json={"title": "Admin Case", "case_type": "civil_rights"},
    )
    assert admin_case_resp.status_code == 201
    admin_case_id = admin_case_resp.get_json()["case"]["id"]

    idor_patch = client.patch(
        f"/api/documents/{doc_id}",
        headers=auth_headers,
        json={"case_id": admin_case_id},
    )
    assert idor_patch.status_code == 404
    assert idor_patch.get_json()["code"] == "CASE_NOT_FOUND"

    # Valid PATCH links case, updates category, and renames original_name
    patch_resp = client.patch(
        f"/api/documents/{doc_id}",
        headers=auth_headers,
        json={"case_id": case_id, "category": "agreement", "original_name": "final_contract.txt"},
    )
    assert patch_resp.status_code == 200
    updated = patch_resp.get_json()["document"]
    assert updated["case_id"] == case_id
    assert updated["doc_category"] == "agreement"
    assert updated["original_name"] == "final_contract.txt"
