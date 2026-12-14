"""Tests for PR #16: Admin & Health Blueprints and slim app factory."""


def test_all_blueprints_registered(app):
    expected = {"health", "auth", "dashboard", "cases", "documents", "reports", "assistant", "admin"}
    assert expected.issubset(set(app.blueprints.keys()))


def test_admin_knowledge_crud_and_rbacs(client, auth_headers, admin_headers):
    # Non-admin denied
    assert client.get("/api/admin/knowledge", headers=auth_headers).status_code == 403

    add = client.post(
        "/api/admin/knowledge",
        headers=admin_headers,
        json={
            "title": "Employment Rights Act 1996",
            "domain": "employment",
            "jurisdiction": "UK",
            "content": "Section 94 right not to be unfairly dismissed.",
        },
    )
    assert add.status_code == 201
    doc_id = add.get_json()["doc"]["id"]

    listed = client.get("/api/admin/knowledge", headers=admin_headers)
    assert listed.status_code == 200
    assert len(listed.get_json()["docs"]) == 1

    deleted = client.delete(f"/api/admin/knowledge/{doc_id}", headers=admin_headers)
    assert deleted.status_code == 200
