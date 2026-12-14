"""Tests for PR #4: PDF XML escaping and authenticated report download."""

from unittest.mock import patch

from agents.report_generator import generate_pdf
from models import Case, db


def test_generate_pdf_handles_xml_special_characters(tmp_path):
    pdf_path = tmp_path / "nested" / "report.pdf"
    report_text = (
        "# Heading & Overview\n"
        "## Applicable Law <Section 1 & 2>\n"
        "- Claims against Smith & Jones Corp (damages < $5,000 & > $1,000)\n"
        "Pay **promptly** within 14 days.\n"
        "⚠️ Disclaimer: <General info & not legal advice>"
    )
    ok = generate_pdf(
        report_text=report_text,
        case_title="Smith & Jones <Dispute>",
        client_name="Alice & Bob",
        output_path=str(pdf_path),
    )
    assert ok is True
    assert pdf_path.exists()
    assert pdf_path.read_bytes().startswith(b"%PDF")


def test_generate_and_download_report_requires_auth_and_succeeds(app, client, auth_headers):
    create_resp = client.post(
        "/api/cases",
        headers=auth_headers,
        json={"title": "R&D Contract <Dispute>", "case_type": "business"},
    )
    case_id = create_resp.get_json()["case"]["id"]

    with app.app_context():
        case = db.session.get(Case, case_id)
        case.research = "## Applicable Law\nContract Act & Remedies"
        case.advice = "## Your Legal Position\nKeep records <30 days."
        db.session.commit()

    with patch(
        "agents.report_generator.watsonx_client.chat",
        return_value="## Executive Summary\nClient & Employer dispute <details> & **bold**.",
    ):
        gen_resp = client.post(f"/api/cases/{case_id}/report", headers=auth_headers)

    assert gen_resp.status_code == 201
    data = gen_resp.get_json()
    assert data["pdf_ready"] is True
    report_id = data["report"]["id"]

    # Unauthenticated download is rejected
    assert client.get(f"/api/reports/{report_id}/download").status_code == 401

    # Authenticated download returns valid PDF bytes
    dl_resp = client.get(f"/api/reports/{report_id}/download", headers=auth_headers)
    assert dl_resp.status_code == 200
    assert dl_resp.data.startswith(b"%PDF")


def test_index_html_uses_authenticated_download_helper():
    from pathlib import Path
    combined = (
        Path("templates/index.html").read_text(encoding="utf-8")
        + Path("static/js/reports.js").read_text(encoding="utf-8")
    )
    assert "downloadReport(" in combined
    assert 'href="/api/reports/' not in combined
