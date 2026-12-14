"""Tests for PR #74: Citation Verifier & Hallucination Guard."""

import json

from models import KnowledgeDoc, db
from services.citation_verifier import extract_citations, verify_citations


def test_citation_extraction_and_plausibility():
    text = (
        "Under Section 138 of the Negotiable Instruments Act, 1881 [Source 1], "
        "and Sharma v. State of Maharashtra (2022), notice is mandatory. "
        "Avoid citing Fake Case v. Nobody (2099) or [citation needed]."
    )
    extracted = extract_citations(text)
    assert any("138" in s["section"] for s in extracted["statutes"])
    assert any("Sharma" in c["citation"] for c in extracted["cases"])
    assert extracted["source_refs"] == [1]

    sources = [
        {
            "title": "Negotiable Instruments Act Section 138",
            "content": "Dishonour of cheque for insufficiency under Section 138. Sharma v. State of Maharashtra.",
        }
    ]
    report = verify_citations(text, kb_sources=sources, current_year=2026)
    assert report["hallucination_risk"] == "high"
    warning_types = {w["type"] for w in report["warnings"]}
    assert "placeholder_citation" in warning_types
    assert "implausible_year" in warning_types or "future_case_year" in warning_types
    assert any(v["citation"] == "[Source 1]" for v in report["verified"])


def test_verify_citations_endpoint_with_kb_grounding(client, auth_headers):
    with client.application.app_context():
        doc = KnowledgeDoc(
            title="Indian Contract Act Section 73 Damages",
            domain="business",
            jurisdiction="India",
            content="Section 73 of the Indian Contract Act provides compensation for breach of contract.",
        )
        db.session.add(doc)
        db.session.commit()

    resp = client.post(
        "/api/research/verify-citations",
        headers=auth_headers,
        data=json.dumps({
            "text": "Claimants may seek damages under Section 73 of the Indian Contract Act [Source 1].",
            "domain": "business",
            "jurisdiction": "India",
            "query": "Section 73 Indian Contract Act damages",
        }),
        content_type="application/json",
    )
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["kb_checked"] is True
    assert body["grounding_score"] >= 0.8
    assert body["hallucination_risk"] == "low"

    bad = client.post(
        "/api/research/verify-citations",
        headers=auth_headers,
        data=json.dumps({
            "text": "Under [Source 99] and Fictional v. Mars Corp (2099), TODO insert citation.",
            "sources": [{"title": "Local Tenancy Act", "content": "Rent receipt rules."}],
        }),
        content_type="application/json",
    )
    assert bad.status_code == 200
    bad_body = bad.get_json()
    assert bad_body["hallucination_risk"] == "high"
    assert bad_body["grounding_score"] < 0.5
