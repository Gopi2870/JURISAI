"""Tests for PR #36: Case Notes CRUD and JSON/Markdown Case Export endpoints."""

import json


def _create_sample_case(client, auth_headers):
    resp = client.post(
        "/api/cases",
        headers=auth_headers,
        json={
            "title": "Wage Theft Claim",
            "case_type": "employment",
            "country": "India",
            "state": "Karnataka",
            "description": "Unpaid overtime for 3 months.",
        },
    )
    assert resp.status_code == 201
    return resp.get_json()["case"]["id"]


def test_case_notes_crud_and_ownership(client, auth_headers, admin_headers):
    case_id = _create_sample_case(client, auth_headers)

    # Create note
    create_resp = client.post(
        f"/api/cases/{case_id}/notes",
        headers=auth_headers,
        json={"content": "Submitted attendance sheet copy.", "is_internal": False},
    )
    assert create_resp.status_code == 201
    note = create_resp.get_json()["note"]
    assert note["content"] == "Submitted attendance sheet copy."
    assert note["is_internal"] is False

    # List notes
    list_resp = client.get(f"/api/cases/{case_id}/notes", headers=auth_headers)
    assert list_resp.status_code == 200
    assert len(list_resp.get_json()["notes"]) == 1

    # Update note
    patch_resp = client.patch(
        f"/api/cases/{case_id}/notes/{note['id']}",
        headers=auth_headers,
        json={"content": "Submitted signed attendance sheet.", "is_internal": True},
    )
    assert patch_resp.status_code == 200
    assert patch_resp.get_json()["note"]["is_internal"] is True
    assert "signed" in patch_resp.get_json()["note"]["content"]

    # Non-owner cannot read/write notes on someone else's case
    other_resp = client.get(f"/api/cases/{case_id}/notes", headers=admin_headers)
    assert other_resp.status_code == 404

    # Delete note
    del_resp = client.delete(f"/api/cases/{case_id}/notes/{note['id']}", headers=auth_headers)
    assert del_resp.status_code == 200
    assert del_resp.get_json()["deleted"] == note["id"]


def test_case_export_json_and_markdown(client, auth_headers):
    case_id = _create_sample_case(client, auth_headers)
    client.post(f"/api/cases/{case_id}/notes", headers=auth_headers, json={"content": "Note 1"})

    json_resp = client.get(f"/api/cases/{case_id}/export?format=json", headers=auth_headers)
    assert json_resp.status_code == 200
    assert "attachment;" in json_resp.headers.get("Content-Disposition", "")
    exported = json.loads(json_resp.data.decode("utf-8"))
    assert exported["case"]["title"] == "Wage Theft Claim"
    assert len(exported["notes"]) == 1

    md_resp = client.get(f"/api/cases/{case_id}/export?format=md", headers=auth_headers)
    assert md_resp.status_code == 200
    md_text = md_resp.data.decode("utf-8")
    assert "# Case Export: Wage Theft Claim" in md_text
    assert "Note 1" in md_text

    bad_resp = client.get(f"/api/cases/{case_id}/export?format=xml", headers=auth_headers)
    assert bad_resp.status_code == 400
    assert bad_resp.get_json()["code"] == "INVALID_EXPORT_FORMAT"
