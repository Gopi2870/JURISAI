"""Tests for PR #54: Starter Legal Knowledge Base seeder and admin seed endpoint."""

from agents.rag_agent import _retrieve_knowledge
from models import db
from services.kb_seeder import STARTER_KB_DOCS


def test_admin_seed_knowledge_is_idempotent_and_powers_rag(client, app, auth_headers, admin_headers):
    # Citizen cannot trigger seed
    assert client.post("/api/admin/knowledge/seed", headers=auth_headers).status_code == 403

    # First admin seed inserts all starter docs
    first = client.post("/api/admin/knowledge/seed", headers=admin_headers)
    assert first.status_code == 200
    d1 = first.get_json()
    assert d1["inserted"] == len(STARTER_KB_DOCS)
    assert d1["skipped"] == 0
    assert d1["total"] == len(STARTER_KB_DOCS)

    # Second seed skips duplicates cleanly
    second = client.post("/api/admin/knowledge/seed", headers=admin_headers)
    assert second.status_code == 200
    d2 = second.get_json()
    assert d2["inserted"] == 0
    assert d2["skipped"] == len(STARTER_KB_DOCS)

    # RAG retriever retrieves relevant domain/jurisdiction docs from seeded KB
    with app.app_context():
        results = _retrieve_knowledge("employment", "India", db, query_text="unpaid overtime wages")
        assert len(results) >= 1
        assert "Wages" in results[0]["title"] or "Overtime" in results[0]["title"]
