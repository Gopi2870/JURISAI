"""Tests for PR #37: Knowledge Base search/detail and admin PATCH endpoints."""


def test_knowledge_search_detail_and_admin_patch(client, auth_headers, admin_headers):
    # Seed 2 knowledge documents via admin API
    r1 = client.post(
        "/api/admin/knowledge",
        headers=admin_headers,
        json={
            "title": "Minimum Wages Act 1948",
            "domain": "employment",
            "jurisdiction": "India",
            "doc_type": "statute",
            "content": "Employers must pay statutory minimum wages across scheduled industries.",
        },
    )
    assert r1.status_code == 201
    doc_id = r1.get_json()["doc"]["id"]

    r2 = client.post(
        "/api/admin/knowledge",
        headers=admin_headers,
        json={
            "title": "Model Tenancy Guidelines",
            "domain": "housing",
            "jurisdiction": "India",
            "doc_type": "guideline",
            "content": "Security deposit limits and notice period protections for tenants.",
        },
    )
    assert r2.status_code == 201

    # Citizen searches knowledge base by keyword and domain
    search_resp = client.get("/api/knowledge?q=wages&domain=employment", headers=auth_headers)
    assert search_resp.status_code == 200
    data = search_resp.get_json()
    assert data["total"] == 1
    assert data["docs"][0]["title"] == "Minimum Wages Act 1948"

    # Citizen fetches full doc detail
    detail_resp = client.get(f"/api/knowledge/{doc_id}", headers=auth_headers)
    assert detail_resp.status_code == 200
    assert "scheduled industries" in detail_resp.get_json()["doc"]["content"]

    # Non-admin cannot PATCH knowledge doc
    forbid_resp = client.patch(
        f"/api/admin/knowledge/{doc_id}",
        headers=auth_headers,
        json={"title": "Hacked"},
    )
    assert forbid_resp.status_code == 403

    # Admin updates knowledge doc
    patch_resp = client.patch(
        f"/api/admin/knowledge/{doc_id}",
        headers=admin_headers,
        json={"title": "Minimum Wages Act 1948 (Updated)", "source_url": "https://indiacode.nic.in"},
    )
    assert patch_resp.status_code == 200
    updated = patch_resp.get_json()["doc"]
    assert updated["title"] == "Minimum Wages Act 1948 (Updated)"
    assert updated["source_url"] == "https://indiacode.nic.in"

    # Non-existent detail returns 404
    assert client.get("/api/knowledge/does-not-exist", headers=auth_headers).status_code == 404
