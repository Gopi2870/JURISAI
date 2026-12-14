"""Tests for PR #55: Enhanced PDF reports with compliance & contract risk tables."""

import json
from unittest.mock import patch

from agents.report_generator import generate_pdf
from models import Case, Document, User, db
from services.agent_pipeline import generate_case_report


def test_generate_pdf_with_compliance_and_document_tables(tmp_path):
    pdf_out = tmp_path / "enhanced.pdf"
    ok = generate_pdf(
        "# Case Summary\n\n## Findings\n- Employer <withheld> overtime & bonus.",
        case_title="Smith & Co <Dispute>",
        client_name="Alice",
        output_path=str(pdf_out),
        compliance_data={
            "compliance_status": "non_compliant",
            "compliance_score": 35,
            "applicable_laws": ["Minimum Wages Act", "Payment of Wages Act"],
        },
        document_summaries=[
            {
                "name": "employment_contract & terms.pdf",
                "category": "contract",
                "risk_score": "high",
                "summary": "Includes broad non-compete & <unilateral> termination clause.",
            }
        ],
    )
    assert ok is True
    assert pdf_out.exists()
    assert pdf_out.read_bytes().startswith(b"%PDF-")


def test_generate_case_report_embeds_compliance_and_docs(app, tmp_path):
    with app.app_context():
        u = User(email="rep55@example.com", password_hash="h", full_name="Rep User")
        db.session.add(u)
        db.session.flush()
        c = Case(
            user_id=u.id,
            title="Report Case",
            case_type="employment",
            research="Statute research",
            advice="Legal advice",
            compliance=json.dumps({"compliance_status": "needs_review", "compliance_score": 65}),
        )
        db.session.add(c)
        db.session.flush()
        db.session.add(
            Document(
                user_id=u.id,
                case_id=c.id,
                filename="doc.txt",
                original_name="offer.txt",
                file_type="txt",
                doc_category="offer_letter",
                analysis=json.dumps({"risk_score": "medium", "summary": "30 day notice"}),
            )
        )
        db.session.commit()

        with patch("watsonx_client.chat", return_value="## Executive Summary\nCompleted analysis."):
            report, _, ok = generate_case_report(c, u.id, u.full_name, str(tmp_path))

        assert ok is True
        saved = json.loads(report.content)
        assert saved["compliance"]["compliance_score"] == 65
        assert saved["documents"][0]["risk_score"] == "medium"
