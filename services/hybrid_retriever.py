"""Hybrid BM25 + TF-IDF cosine retriever with overlapping passage chunking."""

import math
import re
from collections import Counter

_STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "from", "are", "was", "were",
    "have", "has", "had", "not", "but", "can", "all", "any", "into", "under",
    "about", "which", "when", "where", "your", "their", "they", "will", "what",
}


def tokenize(text: str) -> list[str]:
    """Lowercase alphanumeric tokenizer filtering short tokens and stopwords."""
    return [tok for tok in re.findall(r"[a-z0-9]{2,}", (text or "").lower()) if tok not in _STOPWORDS]


def chunk_text(text: str, chunk_size: int = 450, overlap: int = 80) -> list[str]:
    """Split *text* into overlapping character chunks without breaking short inputs."""
    cleaned = (text or "").strip()
    if not cleaned:
        return [""]
    if len(cleaned) <= chunk_size:
        return [cleaned]

    chunks: list[str] = []
    step = max(1, chunk_size - overlap)
    idx = 0
    while idx < len(cleaned):
        chunks.append(cleaned[idx:idx + chunk_size])
        if idx + chunk_size >= len(cleaned):
            break
        idx += step
    return chunks


def rank_documents(
    query_text: str,
    docs: list,
    domain: str = "",
    jurisdiction: str = "",
    top_k: int = 5,
    chunk_size: int = 450,
    overlap: int = 80,
) -> list[dict]:
    """Rank KnowledgeDoc candidates via chunked hybrid BM25 + TF-IDF cosine + metadata boosts."""
    if not docs:
        return []

    q_tokens = tokenize(f"{query_text} {domain} {jurisdiction}")
    passages: list[tuple[object, str, list[str]]] = []
    for doc in docs:
        for ch in chunk_text(doc.content or "", chunk_size=chunk_size, overlap=overlap):
            passages.append((doc, ch, tokenize(f"{doc.title} {ch}")))

    n_pass = len(passages)
    avg_len = sum(len(toks) for _, _, toks in passages) / max(1, n_pass)
    df: Counter[str] = Counter()
    for _, _, toks in passages:
        df.update(set(toks))

    idf = {t: math.log((n_pass + 1) / (f + 1)) + 1.0 for t, f in df.items()}
    bm25_idf = {t: math.log((n_pass - f + 0.5) / (f + 0.5) + 1.0) for t, f in df.items()}

    def _tfidf(toks: list[str]) -> dict[str, float]:
        if not toks:
            return {}
        counts = Counter(toks)
        total = len(toks)
        return {t: (c / total) * idf.get(t, 1.0) for t, c in counts.items()}

    def _cosine(v1: dict[str, float], v2: dict[str, float]) -> float:
        if not v1 or not v2:
            return 0.0
        dot = sum(w * v2.get(t, 0.0) for t, w in v1.items())
        n1 = math.sqrt(sum(w * w for w in v1.values()))
        n2 = math.sqrt(sum(w * w for w in v2.values()))
        return dot / (n1 * n2) if n1 and n2 else 0.0

    def _bm25(toks: list[str], k1: float = 1.5, b: float = 0.75) -> float:
        if not toks or not q_tokens:
            return 0.0
        counts = Counter(toks)
        dl = len(toks)
        score = 0.0
        for qt in set(q_tokens):
            tf = counts.get(qt, 0)
            if tf == 0:
                continue
            denom = tf + k1 * (1.0 - b + b * (dl / max(1.0, avg_len)))
            score += bm25_idf.get(qt, 0.0) * (tf * (k1 + 1.0)) / denom
        return score / max(1.0, len(set(q_tokens)) * 2.5)

    q_vec = _tfidf(q_tokens)
    dom_l = (domain or "").strip().lower()
    jur_l = (jurisdiction or "").strip().lower()

    best_by_title: dict[str, tuple[float, dict]] = {}
    for doc, chunk_str, toks in passages:
        cos = _cosine(q_vec, _tfidf(toks))
        bm25 = _bm25(toks)
        score = 0.55 * cos + 0.45 * min(1.0, bm25)
        if dom_l and (doc.domain or "").strip().lower() == dom_l:
            score += 0.15
        if jur_l and jur_l in (doc.jurisdiction or "").strip().lower():
            score += 0.10
        entry = {
            "title": doc.title,
            "content": chunk_str[:800],
            "source": doc.source_url or "Internal KB",
            "score": round(score, 4),
        }
        prev = best_by_title.get(doc.title)
        if prev is None or score > prev[0]:
            best_by_title[doc.title] = (score, entry)

    ranked = sorted(best_by_title.values(), key=lambda pair: pair[0], reverse=True)
    return [item for _, item in ranked[:top_k]]
