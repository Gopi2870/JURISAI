"""Tests for PR #53: TF-IDF cosine-similarity ranking in RAG Knowledge Base retrieval."""

from unittest.mock import patch

from agents.rag_agent import rank_documents, run
from models import KnowledgeDoc, db


def test_tfidf_rank_documents_orders_by_relevance():
    docs = [
        KnowledgeDoc(
            title="Traffic Violations Act",
            domain="other",
            jurisdiction="India",
            content="Speeding fines and driving license suspension procedures.",
            source_url="https://example.org/traffic",
        ),
        KnowledgeDoc(
            title="Payment of Gratuity & Overtime Wages",
            domain="employment",
            jurisdiction="India",
            content="Employees working overtime hours are entitled to double overtime wages.",
            source_url="https://example.org/overtime",
        ),
        KnowledgeDoc(
            title="Model Tenancy Deposit Rule",
            domain="housing",
            jurisdiction="India",
            content="Residential landlords cannot demand more than two months security deposit.",
            source_url="https://example.org/tenancy",
        ),
    ]

    ranked = rank_documents(
        "My employer refuses to pay overtime wages for extra hours worked",
        docs,
        domain="employment",
        jurisdiction="India",
        top_k=2,
    )
    assert len(ranked) == 2
    assert ranked[0]["title"] == "Payment of Gratuity & Overtime Wages"
    assert ranked[0]["score"] > ranked[1]["score"]


def test_rag_agent_run_injects_top_ranked_kb_context(app):
    with app.app_context():
        db.session.add(
            KnowledgeDoc(
                title="Consumer E-Commerce Refund Rules 2020",
                domain="consumer",
                jurisdiction="India",
                content="E-commerce entities must process refunds for defective goods within statutory timelines.",
            )
        )
        db.session.add(
            KnowledgeDoc(
                title="Unrelated Zoning Statute",
                domain="housing",
                jurisdiction="UK",
                content="Commercial zoning permits and municipal setbacks.",
            )
        )
        db.session.commit()

        captured = {}

        def _fake_chat(messages, **_kwargs):
            captured["prompt"] = messages[0]["content"]
            return "## Applicable Law & Statutes\nRefund rules apply."

        with patch("watsonx_client.chat", side_effect=_fake_chat):
            out = run("Online seller refused refund for defective laptop", "India", "consumer", app=app)

        assert "Refund rules apply" in out
        assert "Consumer E-Commerce Refund Rules 2020" in captured["prompt"]
