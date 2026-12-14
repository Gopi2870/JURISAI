"""
RAG (Retrieval-Augmented Generation) Legal Research Agent.

Retrieves relevant knowledge from the local database first,
then synthesises with WatsonX to produce cited legal research.
"""

import math
import re
from collections import Counter

import watsonx_client
from services.i18n import language_prompt_directive

_STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "from", "are", "was", "were",
    "have", "has", "had", "not", "but", "can", "all", "any", "into", "under",
    "about", "which", "when", "where", "your", "their", "they", "will", "what",
}


def _tokenize(text: str) -> list[str]:
    return [tok for tok in re.findall(r"[a-z0-9]{2,}", (text or "").lower()) if tok not in _STOPWORDS]


def rank_documents(
    query_text: str,
    docs: list,
    domain: str = "",
    jurisdiction: str = "",
    top_k: int = 5,
) -> list[dict]:
    """Rank KnowledgeDoc candidates by TF-IDF cosine similarity plus metadata boosts."""
    if not docs:
        return []

    q_tokens = _tokenize(f"{query_text} {domain} {jurisdiction}")
    doc_tokens_list = [_tokenize(f"{d.title} {d.content}") for d in docs]

    n_docs = len(docs)
    df: Counter[str] = Counter()
    for tokens in doc_tokens_list:
        df.update(set(tokens))

    idf = {term: math.log((n_docs + 1) / (freq + 1)) + 1.0 for term, freq in df.items()}

    def _tfidf_vec(tokens: list[str]) -> dict[str, float]:
        if not tokens:
            return {}
        counts = Counter(tokens)
        total = len(tokens)
        return {t: (c / total) * idf.get(t, 1.0) for t, c in counts.items()}

    def _cosine(v1: dict[str, float], v2: dict[str, float]) -> float:
        if not v1 or not v2:
            return 0.0
        dot = sum(w * v2.get(t, 0.0) for t, w in v1.items())
        n1 = math.sqrt(sum(w * w for w in v1.values()))
        n2 = math.sqrt(sum(w * w for w in v2.values()))
        return dot / (n1 * n2) if n1 and n2 else 0.0

    q_vec = _tfidf_vec(q_tokens)
    scored: list[tuple[float, dict]] = []
    dom_l = (domain or "").strip().lower()
    jur_l = (jurisdiction or "").strip().lower()

    for doc, tokens in zip(docs, doc_tokens_list):
        d_vec = _tfidf_vec(tokens)
        score = _cosine(q_vec, d_vec)
        if dom_l and (doc.domain or "").strip().lower() == dom_l:
            score += 0.15
        if jur_l and jur_l in (doc.jurisdiction or "").strip().lower():
            score += 0.10
        scored.append((
            score,
            {
                "title": doc.title,
                "content": (doc.content or "")[:800],
                "source": doc.source_url or "Internal KB",
                "score": round(score, 4),
            },
        ))

    scored.sort(key=lambda pair: pair[0], reverse=True)
    return [item for _, item in scored[:top_k]]


def _retrieve_knowledge(domain: str, jurisdiction: str, db, query_text: str = "") -> list[dict]:
    """Retrieve and rank relevant knowledge base docs from DB using TF-IDF similarity."""
    try:
        from models import KnowledgeDoc
        query = KnowledgeDoc.query
        if domain:
            query = query.filter(
                (KnowledgeDoc.domain == domain) | (KnowledgeDoc.domain.is_(None))
            )
        if jurisdiction:
            query = query.filter(
                (KnowledgeDoc.jurisdiction.ilike(f"%{jurisdiction}%"))
                | (KnowledgeDoc.jurisdiction.is_(None))
            )
        candidates = query.limit(50).all()
        if not candidates and (domain or jurisdiction):
            candidates = KnowledgeDoc.query.limit(50).all()
        return rank_documents(query_text, candidates, domain=domain, jurisdiction=jurisdiction, top_k=5)
    except Exception:
        return []


SYSTEM_PROMPT = """You are an expert legal researcher with deep knowledge of law across
major jurisdictions (US, UK, EU, India, Canada, Australia, and others).

Using the provided knowledge context (if any) AND your training knowledge:
1. Identify the 3-5 most relevant legal principles, statutes, or regulations with CITATIONS.
2. Cite landmark cases or key precedents with case names, years, and brief descriptions.
3. Summarise the legal standards courts/tribunals apply to this type of issue.
4. Flag jurisdictional nuances that could affect the outcome.
5. Note any recent developments (post-2020) in this area.

ALWAYS:
- Format citations as: [Statute Name, Section X] or [Case Name (Year)]
- Use headings:
  ## Applicable Law & Statutes
  ## Key Cases & Precedents
  ## Legal Standards Applied
  ## Jurisdictional Notes
  ## Recent Developments
- End with: ⚠️ DISCLAIMER: This is general legal information, not legal advice.

Be precise. Indicate uncertainty where it exists."""


def run(
    intake_summary: str,
    jurisdiction: str,
    domain: str,
    app=None,
    language: str = "English",
) -> str:
    """
    Run RAG-enhanced legal research.

    Args:
        intake_summary: Factual summary of the user's legal issue.
        jurisdiction:   Country or state/province.
        domain:         Legal domain.
        app:            Flask app instance (for DB context), optional.

    Returns:
        Formatted legal research report as a string.
    """
    # Retrieve local knowledge — only push a new context if one isn't active
    kb_context = ""
    if app:
        docs = []
        try:
            from flask import current_app  # raises RuntimeError outside a context
            current_app._get_current_object()  # probe: raises if no active context
            # Already inside an app context (e.g. called from a request handler)
            from models import db
            docs = _retrieve_knowledge(domain, jurisdiction, db, query_text=intake_summary)
        except RuntimeError:
            # No active context — push one (e.g. called from a background thread)
            with app.app_context():
                from models import db
                docs = _retrieve_knowledge(domain, jurisdiction, db, query_text=intake_summary)
        if docs:
            kb_context = "\n\n=== KNOWLEDGE BASE CONTEXT ===\n"
            for i, d in enumerate(docs, 1):
                kb_context += f"\n[Source {i}: {d['title']}]\n{d['content']}\n"

    user_msg = (
        f"Legal Domain: {domain}\n"
        f"Jurisdiction: {jurisdiction}\n\n"
        f"Issue Summary:\n{intake_summary}"
        + kb_context
        + "\n\nProvide a comprehensive legal research brief with citations."
        + language_prompt_directive(language)
    )

    return watsonx_client.chat(
        [{"role": "user", "content": user_msg}],
        system_prompt=SYSTEM_PROMPT,
        max_tokens=1800,
        temperature=0.2,
    )
