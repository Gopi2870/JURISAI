"""Tests for PR #63: Drafted legal document DOCX, PDF, and TXT export."""

from models import Case, User, db


def test_export_draft_docx_pdf_txt(client, app, auth_headers):
    with app.app_context():
        u = User.query.filter_by(email="citizen@example.com").first()
        c_empty = Case(user_id=u.id, title="No Draft Case", case_type="consumer")
        c_full = Case(
            user_id=u.id,
            title="Demand Notice Case",
            case_type="employment",
            document="# Formal Demand Notice\n\n## Background\n- Unpaid wages of $2,500 & overtime.",
        )
        db.session.add_all([c_empty, c_full])
        db.session.commit()
        empty_id, full_id = c_empty.id, c_full.id

    no_draft = client.get(f"/api/cases/{empty_id}/draft/export?format=docx", headers=auth_headers)
    assert no_draft.status_code == 400
    assert no_draft.get_json()["code"] == "NO_DRAFT_DOCUMENT"

    docx_resp = client.get(f"/api/cases/{full_id}/draft/export?format=docx", headers=auth_headers)
    assert docx_resp.status_code == 200
    assert docx_resp.data.startswith(b"PK")
    assert ".docx" in docx_resp.headers.get("Content-Disposition", "")

    pdf_resp = client.get(f"/api/cases/{full_id}/draft/export?format=pdf", headers=auth_headers)
    assert pdf_resp.status_code == 200
    assert pdf_resp.data.startswith(b"%PDF-")

    txt_resp = client.get(f"/api/cases/{full_id}/draft/export?format=txt", headers=auth_headers)
    assert txt_resp.status_code == 200
    assert b"Formal Demand Notice" in txt_resp.data

    bad = client.get(f"/api/cases/{full_id}/draft/export?format=rtf", headers=auth_headers)
    assert bad.status_code == 400
    assert bad.get_json()["code"] == "INVALID_EXPORT_FORMAT"
