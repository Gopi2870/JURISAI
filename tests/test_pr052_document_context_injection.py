"""Tests for PR #52: Multi-document case context injection into orchestrator & agents."""

import json
from unittest.mock import patch

from models import Case, Document, User, db
from orchestrator import LegalAidOrchestrator
from services.agent_pipeline import build_case_documents_context, process_case_message


def test_build_case_documents_context_and_serialization(app):
    with app.app_context():
        u = User(email="ev@example.com", password_hash="h", full_name="Ev User")
        db.session.add(u)
        db.session.flush()
        case = Case(user_id=u.id, title="Ev Case", case_type="employment")
        db.session.add(case)
        db.session.flush()
        db.session.add(
            Document(
                user_id=u.id,
                case_id=case.id,
                filename="a.txt",
                original_name="offer.txt",
                file_type="txt",
                doc_category="offer_letter",
                extracted_text="Salary INR 80000 with 60-day notice period.",
            )
        )
        db.session.add(
            Document(
                user_id=u.id,
                case_id=case.id,
                filename="b.txt",
                original_name="payslip.txt",
                file_type="txt",
                doc_category="payslip",
                analysis=json.dumps({"summary": "Missing overtime allowance for March"}),
            )
        )
        db.session.commit()

        digest = build_case_documents_context(case)
        assert "offer.txt" in digest
        assert "60-day notice period" in digest
        assert "payslip.txt" in digest
        assert "Missing overtime allowance" in digest

        orch = LegalAidOrchestrator()
        orch.document_context = digest
        restored = LegalAidOrchestrator.from_dict(orch.to_dict())
        assert restored.document_context == digest
        assert "offer.txt" in restored._build_intake_system_prompt()


def test_process_case_message_injects_document_context_into_analysis(app):
    with app.app_context():
        u = User(email="ev2@example.com", password_hash="h", full_name="Ev2 User")
        db.session.add(u)
        db.session.flush()
        case = Case(user_id=u.id, title="Ev2 Case", case_type="housing")
        db.session.add(case)
        db.session.flush()
        db.session.add(
            Document(
                user_id=u.id,
                case_id=case.id,
                filename="lease.txt",
                original_name="lease_2026.txt",
                file_type="txt",
                doc_category="agreement",
                extracted_text="Security deposit is 10 months rent.",
            )
        )
        db.session.commit()

        intake_json = '```json\n{"summary": "Deposit dispute", "domain": "housing", "jurisdiction": "India"}\n```'
        captured = {}

        def _fake_compliance(summary, jurisdiction, domain, document_text=""):
            captured["doc_text"] = document_text
            return {"status": "checked", "issues": []}

        with (
            patch("watsonx_client.chat", return_value=f"All facts gathered.\n{intake_json}"),
            patch("agents.rag_agent.run", return_value="Model Tenancy Act limits deposit.") as mock_rag,
            patch("agents.advice_agent.run", return_value="Send statutory demand."),
            patch("agents.compliance_agent.run", side_effect=_fake_compliance),
        ):
            res = process_case_message(case, u.id, "Here are all facts", app)

        assert res["stage"] == "document_choice"
        assert "lease_2026.txt" in captured["doc_text"]
        assert "Security deposit is 10 months rent" in mock_rag.call_args[0][0]
