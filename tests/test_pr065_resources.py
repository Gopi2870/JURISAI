"""Tests for PR #65: Legal Aid directory search and case resource matcher."""


def test_legal_aid_directory_search_and_case_match(client, auth_headers, admin_headers):
    # Filter by domain & jurisdiction
    resp = client.get("/api/resources?domain=employment&jurisdiction=India", headers=auth_headers)
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["total"] >= 2
    names = [r["name"] for r in data["resources"]]
    assert any("NALSA" in n or "Labour" in n for n in names)

    # Create case and match resources automatically
    c = client.post(
        "/api/cases",
        headers=auth_headers,
        json={"title": "Unpaid Wages", "case_type": "employment", "country": "US"},
    )
    case_id = c.get_json()["case"]["id"]

    matched = client.get(f"/api/resources/match/{case_id}", headers=auth_headers)
    assert matched.status_code == 200
    m_data = matched.get_json()
    assert m_data["total"] >= 1
    assert any("Labor" in r["name"] or "LawHelp" in r["name"] for r in m_data["resources"])

    # Owner check enforced on match endpoint
    assert client.get(f"/api/resources/match/{case_id}", headers=admin_headers).status_code == 404
