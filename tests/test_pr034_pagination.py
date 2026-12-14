"""Tests for PR #34: Pagination and allow-listed sorting across list endpoints."""

from models import Case, Document, Report, User, db


def test_cases_pagination_and_sorting(client, app, auth_headers):
    with app.app_context():
        user = User.query.filter_by(email="citizen@example.com").first()
        for title in ("Charlie Case", "Alpha Case", "Bravo Case"):
            db.session.add(Case(user_id=user.id, title=title, case_type="Civil"))
        db.session.commit()

    resp = client.get("/api/cases?sort_by=title&order=asc&page=1&per_page=2", headers=auth_headers)
    assert resp.status_code == 200
    data = resp.get_json()
    assert [c["title"] for c in data["cases"]] == ["Alpha Case", "Bravo Case"]
    assert data["total"] == 3
    assert data["pages"] == 2
    assert data["pagination"]["has_next"] is True
    assert data["pagination"]["has_prev"] is False

    resp2 = client.get("/api/cases?sort_by=title&order=asc&page=2&per_page=2", headers=auth_headers)
    data2 = resp2.get_json()
    assert [c["title"] for c in data2["cases"]] == ["Charlie Case"]
    assert data2["pagination"]["has_next"] is False
    assert data2["pagination"]["has_prev"] is True

    # Invalid sort_by / per_page falls back safely
    resp3 = client.get("/api/cases?sort_by=drop_table&per_page=9999&page=-3", headers=auth_headers)
    assert resp3.status_code == 200
    assert resp3.get_json()["page"] == 1
    assert resp3.get_json()["per_page"] == 100


def test_documents_reports_and_admin_users_pagination(client, app, auth_headers, admin_headers):
    with app.app_context():
        user = User.query.filter_by(email="citizen@example.com").first()
        case = Case(user_id=user.id, title="Doc Case", case_type="Labour")
        db.session.add(case)
        db.session.flush()
        for name in ("b.pdf", "a.pdf", "c.pdf"):
            db.session.add(
                Document(user_id=user.id, case_id=case.id, filename=name, original_name=name, file_type="pdf")
            )
            db.session.add(Report(user_id=user.id, case_id=case.id, title=f"Report {name}"))
        for i in range(3):
            db.session.add(User(email=f"user{i}@example.com", password_hash="h", full_name=f"User {i}"))
        db.session.commit()

    doc_resp = client.get("/api/documents?sort_by=original_name&order=asc&page=1&per_page=2", headers=auth_headers)
    assert doc_resp.status_code == 200
    assert [d["original_name"] for d in doc_resp.get_json()["documents"]] == ["a.pdf", "b.pdf"]
    assert doc_resp.get_json()["total"] == 3

    rep_resp = client.get("/api/reports?page=2&per_page=2", headers=auth_headers)
    assert rep_resp.status_code == 200
    assert len(rep_resp.get_json()["reports"]) == 1
    assert rep_resp.get_json()["total"] == 3

    adm_resp = client.get("/api/admin/users?sort_by=email&order=asc&page=1&per_page=2", headers=admin_headers)
    assert adm_resp.status_code == 200
    adm_data = adm_resp.get_json()
    assert len(adm_data["users"]) == 2
    assert adm_data["total"] >= 5
