"""Tests for PR #73: Hybrid BM25 + TF-IDF chunked passage retrieval."""

from models import KnowledgeDoc
from services.hybrid_retriever import chunk_text, rank_documents


def test_chunk_text_creates_overlapping_segments():
    long_doc = "A" * 300 + "B" * 300 + "overtime wages clause here " + "C" * 300
    chunks = chunk_text(long_doc, chunk_size=400, overlap=80)
    assert len(chunks) >= 3
    assert any("overtime wages" in c for c in chunks)


def test_hybrid_ranker_selects_matching_passage_and_deduplicates():
    filler = "General administrative compliance procedures and definitions. " * 15
    doc1 = KnowledgeDoc(
        title="Comprehensive Labour Code",
        domain="employment",
        jurisdiction="India",
        content=filler + "Section 14 guarantees double overtime wages for excess hours.",
    )
    doc2 = KnowledgeDoc(
        title="Residential Lease Rules",
        domain="housing",
        jurisdiction="India",
        content=filler + "Rent deposit receipts and landlord maintenance duties.",
    )
    results = rank_documents(
        "double overtime wages section 14",
        [doc1, doc2],
        domain="employment",
        jurisdiction="India",
        top_k=2,
        chunk_size=350,
        overlap=50,
    )
    assert len(results) == 2
    assert results[0]["title"] == "Comprehensive Labour Code"
    assert "overtime wages" in results[0]["content"]
    assert results[0]["score"] > results[1]["score"]
