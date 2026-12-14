"""Tests for PR #58: CaseDeadline tracker CRUD, upcoming deadlines, and validation."""


def test_case_deadlines_crud_and_upcoming(client, auth_headers, admin_headers):
    case_resp = client.post(
        "/api/cases",
        headers=auth_headers,
        json={"title": "Filing Deadline Case", "case_type": "consumer"},
    )
    case_id = case_resp.get_json()["case"]["id"]

    # Invalid date rejected cleanly
    bad = client.post(
        f"/api/cases/{case_id}/deadlines",
        headers=auth_headers,
        json={"title": "Court Hearing", "due_date": "next-tuesday"},
    )
    assert bad.status_code == 400
    assert bad.get_json()["code"] == "INVALID_DATE"

    # Add two deadlines
    r1 = client.post(
        f"/api/cases/{case_id}/deadlines",
        headers=auth_headers,
        json={"title": "Later Hearing", "due_date": "2027-02-15T10:00:00Z", "priority": "medium"},
    )
    assert r1.status_code == 201
    dl1_id = r1.get_json()["deadline"]["id"]

    r2 = client.post(
        f"/api/cases/{case_id}/deadlines",
        headers=auth_headers,
        json={"title": "Send Legal Notice", "due_date": "2027-01-10T09:00:00Z", "priority": "high"},
    )
    assert r2.status_code == 201

    # Upcoming returns earliest deadline first
    up = client.get("/api/cases/deadlines/upcoming", headers=auth_headers)
    assert up.status_code == 200
    titles = [d["title"] for d in up.get_json()["deadlines"]]
    assert titles == ["Send Legal Notice", "Later Hearing"]

    # Complete one deadline and verify upcoming excludes completed items
    patch = client.patch(
        f"/api/cases/{case_id}/deadlines/{dl1_id}",
        headers=auth_headers,
        json={"status": "completed"},
    )
    assert patch.status_code == 200
    assert patch.get_json()["deadline"]["status"] == "completed"

    up2 = client.get("/api/cases/deadlines/upcoming", headers=auth_headers)
    assert [d["title"] for d in up2.get_json()["deadlines"]] == ["Send Legal Notice"]

    # Cross-user access blocked
    assert client.get(f"/api/cases/{case_id}/deadlines", headers=admin_headers).status_code == 404

    # Delete deadline
    assert client.delete(f"/api/cases/{case_id}/deadlines/{dl1_id}", headers=auth_headers).status_code == 200
