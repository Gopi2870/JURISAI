"""Legal Citation Verification & Hallucination Guard Service.

Extracts statutory references, case-law citations, and bracketed source claims
from AI-generated legal text and scores them against retrieved KB sources and
heuristic plausibility checks (future years, placeholder citations, ungrounded refs).
"""

import re
from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple


_BRACKET_SOURCE_RE = re.compile(r"\[Source\s+(\d+)\]")
_STATUTE_SECTION_RE = re.compile(
    r"\b(?:Section|Sec\.?|Art\.?|Article)\s+(\d+[A-Za-z]?(?:\(\d+\))?)"
    r"(?:\s+of\s+(?:the\s+)?([A-Z][A-Za-z0-9\s,&'-]{3,60}?(?:Act|Code|Constitution|Rules)(?:,\s*\d{4})?))?",
    re.IGNORECASE,
)
_CASE_CITATION_RE = re.compile(
    r"\b([A-Z][A-Za-z.'&-]{1,35}(?:\s+[A-Z][A-Za-z.'&-]{1,35}){0,3}\s+v\.?\s+"
    r"[A-Z][A-Za-z.'&-]{1,35}(?:\s+[A-Z][A-Za-z.'&-]{1,35}){0,3})"
    r"(?:\s*\((\d{4})\))?"
)
_YEAR_RE = re.compile(r"\b(1[89]\d{2}|2\d{3})\b")
_PLACEHOLDER_PATTERNS = (
    re.compile(r"\b(?:XXX+|TBD|TODO|PLACEHOLDER|INSERT\s+CITATION|lorem\s+ipsum)\b", re.IGNORECASE),
    re.compile(r"\[\s*(?:citation\s+needed|source\s*\?)\s*\]", re.IGNORECASE),
    re.compile(r"\bSection\s+9999\b", re.IGNORECASE),
)

_TOKEN_RE = re.compile(r"[a-z0-9]{3,}")
_STOPWORDS = frozenset(
    {
        "the", "and", "for", "with", "that", "this", "from", "under", "act",
        "section", "article", "court", "state", "india", "indian", "law",
        "code", "rules", "case", "versus",
    }
)


def _content_tokens(text: str) -> set:
    return {t for t in _TOKEN_RE.findall((text or "").lower()) if t not in _STOPWORDS}


def extract_citations(text: str) -> Dict[str, List[dict]]:
    """Extract statute sections, case names, bracketed source refs, and flags."""
    content = text or ""
    statutes: List[dict] = []
    seen_statutes = set()
    for match in _STATUTE_SECTION_RE.finditer(content):
        raw = match.group(0).strip()
        key = raw.lower()
        if key not in seen_statutes:
            seen_statutes.add(key)
            statutes.append({
                "citation": raw,
                "section": match.group(1),
                "act": (match.group(2) or "").strip() or None,
            })

    cases: List[dict] = []
    seen_cases = set()
    for match in _CASE_CITATION_RE.finditer(content):
        name = re.sub(r"\s+", " ", match.group(1)).strip()
        key = name.lower()
        if key not in seen_cases:
            seen_cases.add(key)
            cases.append({
                "citation": name,
                "year": int(match.group(2)) if match.group(2) else None,
            })

    source_refs: List[int] = []
    for match in _BRACKET_SOURCE_RE.finditer(content):
        idx = int(match.group(1))
        if idx not in source_refs:
            source_refs.append(idx)

    return {
        "statutes": statutes,
        "cases": cases,
        "source_refs": source_refs,
    }


def _check_plausibility(text: str, extracted: dict, current_year: int) -> List[dict]:
    warnings: List[dict] = []
    for pattern in _PLACEHOLDER_PATTERNS:
        for m in pattern.finditer(text or ""):
            warnings.append({
                "type": "placeholder_citation",
                "detail": f"Placeholder pattern detected: '{m.group(0)}'",
                "severity": "high",
            })

    for m in _YEAR_RE.finditer(text or ""):
        year = int(m.group(1))
        if year > current_year + 1:
            warnings.append({
                "type": "implausible_year",
                "detail": f"Future or implausible citation year: {year}",
                "severity": "high",
            })

    for case in extracted["cases"]:
        yr = case.get("year")
        if yr and yr > current_year:
            warnings.append({
                "type": "future_case_year",
                "detail": f"Case '{case['citation']}' references future year {yr}",
                "severity": "high",
            })

    return warnings


def _ground_against_sources(
    extracted: dict,
    kb_sources: Optional[List[dict]],
) -> Tuple[List[dict], List[dict], List[dict]]:
    sources = kb_sources or []
    if not sources:
        return [], [], []

    corpus_tokens_per_source = []
    for idx, src in enumerate(sources, start=1):
        combined = " ".join(
            str(src.get(k, "") or "") for k in ("title", "content", "snippet", "domain", "citation")
        )
        corpus_tokens_per_source.append((idx, _content_tokens(combined)))

    all_corpus_tokens = set().union(*(toks for _, toks in corpus_tokens_per_source))
    verified: List[dict] = []
    ungrounded: List[dict] = []
    ref_warnings: List[dict] = []

    for ref_num in extracted["source_refs"]:
        if 1 <= ref_num <= len(sources):
            verified.append({"type": "source_ref", "citation": f"[Source {ref_num}]", "matched_source": ref_num})
        else:
            msg = f"[Source {ref_num}] exceeds provided source list ({len(sources)})"
            ungrounded.append({"type": "source_ref", "citation": f"[Source {ref_num}]", "reason": msg})
            ref_warnings.append({"type": "invalid_source_index", "detail": msg, "severity": "high"})

    for item in extracted["statutes"] + extracted["cases"]:
        cit = item["citation"]
        tokens = _content_tokens(cit)
        # If no content tokens beyond stopwords/numbers, check section digits in corpus
        section_num = str(item.get("section") or "").lower()
        matched = False
        if tokens and tokens & all_corpus_tokens:
            overlap_ratio = len(tokens & all_corpus_tokens) / len(tokens)
            matched = overlap_ratio >= 0.4
        elif section_num:
            matched = any(section_num in " ".join(str(s.get(k, "") or "") for k in ("title", "content", "snippet")).lower() for s in sources)

        if matched:
            verified.append({"type": "legal_citation", "citation": cit})
        else:
            ungrounded.append({
                "type": "legal_citation",
                "citation": cit,
                "reason": "Citation terms not found in retrieved KB sources",
            })

    return verified, ungrounded, ref_warnings


def verify_citations(
    text: str,
    kb_sources: Optional[List[dict]] = None,
    current_year: Optional[int] = None,
) -> dict:
    """Verify legal citations in generated text and compute a grounding score.

    Returns a structured report containing extracted citations, verified vs.
    ungrounded citations, hallucination warnings, and ``grounding_score`` (0.0-1.0).
    """
    year_now = current_year or datetime.now(timezone.utc).year
    extracted = extract_citations(text)
    warnings = _check_plausibility(text, extracted, year_now)

    total_citations = (
        len(extracted["statutes"])
        + len(extracted["cases"])
        + len(extracted["source_refs"])
    )

    verified, ungrounded, ref_warnings = _ground_against_sources(extracted, kb_sources)
    warnings.extend(ref_warnings)

    if kb_sources:
        if total_citations > 0:
            base_score = len(verified) / total_citations
        else:
            base_score = 1.0 if not warnings else 0.5
    else:
        # Without KB sources, heuristic score starts at 1.0 minus penalties for warnings
        base_score = 1.0

    penalty = min(0.85, 0.25 * len(warnings))
    grounding_score = round(max(0.0, min(1.0, base_score - penalty)), 4)

    risk_level = "low"
    if grounding_score < 0.5 or any(w["severity"] == "high" for w in warnings):
        risk_level = "high"
    elif grounding_score < 0.8 or ungrounded:
        risk_level = "medium"

    return {
        "extracted": extracted,
        "total_citations": total_citations,
        "verified": verified,
        "ungrounded": ungrounded,
        "warnings": warnings,
        "grounding_score": grounding_score,
        "hallucination_risk": risk_level,
        "kb_checked": bool(kb_sources),
    }
