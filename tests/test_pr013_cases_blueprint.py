"""Tests for PR #13: Cases Blueprint extraction and session tracking."""


def test_cases_blueprint_registered_and_crud_flow(app, client, auth_headers):
    assert "cases" in app.blueprints

    c = client.post(
        "/api/cases",
        headers=auth_headers,
        json={"title": "Blueprint Case", "case_type": "employment", "country": "US"},
    )
    assert c.status_code == 201
    case_id = c.get_json()["case"]["id"]

    health = client.get("/api/health").get_json()
    assert health["active_sessions"] >= 1

    listed = client.get("/api/cases?q=Blueprint", headers=auth_headers)
    assert listed.status_code == 200
    assert len(listed.get_json()["cases"]) == 1

    deleted = client.delete(f"/api/cases/{case_id}", headers=auth_headers)
    assert deleted.status_code == 200
    assert deleted.get_json()["deleted"] == case_id
