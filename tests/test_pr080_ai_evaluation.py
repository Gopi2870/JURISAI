"""Tests for PR #80: Phase 8 AI Evaluation & Golden Benchmark Regression Suite."""

from types import SimpleNamespace

from agents.playbook_agent import benchmark_contract
from agents.triage_agent import triage_issue
from services.citation_verifier import verify_citations
from services.hybrid_retriever import rank_documents
from services.json_repair import parse_structured_json
from services.pii_redactor import redact_pii, restore_pii


def test_golden_hybrid_rag_and_citation_grounding_benchmark():
    docs = [
        SimpleNamespace(
            id="doc-rent",
            title="Model Tenancy Act Security Deposit Cap",
            domain="housing",
            jurisdiction="India",
            source_url="https://kb.example/tenancy",
            content="Section 11 caps residential security deposit at two months rent and mandates refund on vacation.",
        ),
        SimpleNamespace(
            id="doc-wage",
            title="Payment of Wages Act Section 5",
            domain="employment",
            jurisdiction="India",
            source_url=None,
            content="Section 5 requires timely wage disbursement within seven days for establishments under 1000 workers.",
        ),
        SimpleNamespace(
            id="doc-cons",
            title="Consumer Protection E-Commerce Rules",
            domain="consumer",
            jurisdiction="India",
            source_url=None,
            content="Sellers must honor refund timelines for defective goods within statutory periods.",
        ),
    ]

    ranked = rank_documents(
        "security deposit cap residential refund Section 11",
        docs,
        domain="housing",
        jurisdiction="India",
        top_k=2,
    )
    assert ranked
    assert ranked[0]["title"] == "Model Tenancy Act Security Deposit Cap"

    grounded = verify_citations(
        "Under Section 11 of the Model Tenancy Act [Source 1], deposit refunds are mandatory.",
        kb_sources=[{"title": ranked[0]["title"], "content": ranked[0]["content"]}],
    )
    assert grounded["grounding_score"] >= 0.85
    assert grounded["hallucination_risk"] == "low"

    hallucinated = verify_citations(
        "Fake Case v. SpaceX (2099) [Source 77] TBD.",
        kb_sources=[{"title": ranked[0]["title"], "content": ranked[0]["content"]}],
        current_year=2026,
    )
    assert hallucinated["grounding_score"] < 0.5
    assert hallucinated["hallucination_risk"] == "high"


def test_golden_triage_pii_json_and_playbook_benchmarks():
    golden_cases = [
        ("Employer fired me without notice and withheld last month salary.", "employment", "medium"),
        ("Landlord issued eviction notice and threatened lockout tomorrow.", "housing", "high"),
        ("Police arrested my brother without bail hearing.", "criminal", "high"),
        ("Merchant refused warranty refund for defective phone.", "consumer", "low"),
        ("Spouse seeking divorce and child custody mediation.", "family", "low"),
        ("Startup vendor breached NDA and unpaid invoice dispute.", "business", "medium"),
    ]
    correct_domains = 0
    for text, expected_domain, expected_urgency in golden_cases:
        out = triage_issue(text)
        if out["domain"] == expected_domain:
            correct_domains += 1
        assert out["urgency"] == expected_urgency
    assert correct_domains >= 5

    # JSON repair fallback evaluation
    repaired = parse_structured_json(
        "{'risk_level': 'medium', 'issues': ['missing cure period'],}",
        required_keys=("risk_level", "issues", "summary"),
        defaults={"summary": "Default summary"},
    )
    assert repaired is not None
    assert repaired["risk_level"] == "medium"
    assert repaired["summary"] == "Default summary"

    # PII round-trip evaluation
    raw_pii = "Email counsel@firm.com, SSN 123-45-6789, PAN ABCDE1234F, card 4111-2222-3333-4444."
    redacted = redact_pii(raw_pii, mode="token")
    assert redacted["total_redacted"] == 4
    assert restore_pii(redacted["redacted_text"], redacted["mapping"]) == raw_pii

    # Playbook risk separation
    bad_pb = benchmark_contract(
        "Employer may terminate immediately at any time without notice; 24 months non-compete; unlimited liability.",
        contract_type="employment",
    )
    good_pb = benchmark_contract(
        "Mutual 30 days notice; liability capped to annual fees.",
        contract_type="vendor",
    )
    assert bad_pb["fairness_score"] < good_pb["fairness_score"] - 30
