"""Tests for PR #85: SQL Query Consolidation and N+1 Prevention."""

import json

from models import CaseNote, Document, db
from services.query_optimizer import track_sql_queries


def _create_cases(client, auth_headers, count: int) -> list[str]:
    ids = []
    for idx in range(count):
        resp = client.post(
            "/api/cases",
            headers=auth_headers,
            data=json.dumps({
                "title": f"Case {idx}",
                "case_type": "employment",
                "country": "India",
            }),
            content_type="application/json",
        )
        assert resp.status_code == 201
        ids.append(resp.get_json()["case"]["id"])
    return ids


def test_list_cases_executes_constant_o1_queries_regardless_of_case_count(client, auth_headers):
    case_ids = _create_cases(client, auth_headers, 2)
    with client.application.app_context():
        uid = db.session.query(Document).count()  # force session init
        assert uid >= 0
        doc = Document(
            user_id=client.get("/api/auth/me", headers=auth_headers).get_json()["user"]["id"],
            case_id=case_ids[0],
            filename="f1.txt",
            original_name="f1.txt",
            file_type="txt",
        )
        note = CaseNote(
            case_id=case_ids[0],
            user_id=doc.user_id,
            author_role="citizen",
            content="Initial note",
        )
        db.session.add_all([doc, note])
        db.session.commit()

        with track_sql_queries(db.engine) as queries_2:
            r2 = client.get("/api/cases", headers=auth_headers)
        assert r2.status_code == 200
        first_item = next(c for c in r2.get_json()["cases"] if c["id"] == case_ids[0])
        assert first_item["document_count"] == 1
        assert first_item["note_count"] == 1

    # Add 6 more cases and confirm query count stays identical (O(1), no N+1)
    _create_cases(client, auth_headers, 6)
    with client.application.app_context():
        with track_sql_queries(db.engine) as queries_8:
            r8 = client.get("/api/cases?per_page=20", headers=auth_headers)
        assert r8.status_code == 200
        assert len(r8.get_json()["cases"]) == 8
        assert len(queries_8) == len(queries_2)


def test_admin_analytics_grouped_query_budget(client, admin_headers):
    with client.application.app_context():
        with track_sql_queries(db.engine) as queries:
            resp = client.get("/api/admin/analytics", headers=admin_headers)
    assert resp.status_code == 200
    body = resp.get_json()
    assert "users_by_role" in body
    assert "total_cases" in body
    # Auth lookup + token revocation check + 4 consolidated aggregate queries
    assert len(queries) <= 7
