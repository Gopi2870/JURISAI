"""AI-Assisted Legal Issue Triage, Urgency Scoring, and Escalation Engine."""

import logging
import re
from typing import Dict, List

import config
from services.json_repair import parse_structured_json
from watsonx_client import WatsonXError, chat

logger = logging.getLogger(__name__)

_DOMAIN_KEYWORDS: Dict[str, tuple[str, ...]] = {
    "employment": (
        "salary", "wages", "termination", "fired", "dismissal", "severance",
        "employer", "workplace", "harassment", "overtime", "payslip", "pf", "gratuity",
    ),
    "family": (
        "divorce", "custody", "alimony", "maintenance", "child support",
        "marriage", "spouse", "guardianship", "domestic", "visitation",
    ),
    "housing": (
        "eviction", "landlord", "tenant", "lease", "rent", "security deposit",
        "notice to vacate", "foreclosure", "apartment", "habitability",
    ),
    "criminal": (
        "arrest", "bail", "fir", "police", "warrant", "chargesheet", "prosecution",
        "assault", "theft", "detention", "custody", "subpoena",
    ),
    "immigration": (
        "visa", "deportation", "asylum", "passport", "work permit", "green card",
        "citizenship", "residency", "overstay", "naturalization",
    ),
    "consumer": (
        "refund", "defective", "warranty", "merchant", "consumer", "scam",
        "unfair trade", "insurance claim", "ecommerce", "overcharge",
    ),
    "civil_rights": (
        "discrimination", "civil rights", "constitutional", "free speech",
        "equal protection", "retaliation", "ada", "disability access",
    ),
    "business": (
        "breach of contract", "contract", "invoice", "partnership", "nda",
        "intellectual property", "trademark", "copyright", "vendor", "commercial",
    ),
}

_HIGH_URGENCY_CUES = (
    "arrest", "warrant", "eviction", "evict", "deportation", "deport",
    "tomorrow", "tonight", "24 hours", "48 hours", "court date", "hearing",
    "injunction", "restraining order", "foreclosure", "police", "detained",
    "imminent", "deadline expires",
)

_MEDIUM_URGENCY_CUES = (
    "notice", "dispute", "unpaid", "terminated", "breach", "claim",
    "complaint", "threat", "withheld", "overdue", "demand letter",
)

_RECOMMENDED_DOCS: Dict[str, List[str]] = {
    "employment": ["Employment contract / offer letter", "Recent payslips", "Termination or warning notice"],
    "housing": ["Signed lease agreement", "Rent receipts & deposit proof", "Landlord notices / messages"],
    "family": ["Marriage / birth certificates", "Financial & income statements", "Prior court orders"],
    "criminal": ["FIR / charge sheet or citation", "Bail order", "Witness or incident timeline"],
    "immigration": ["Passport & current visa pages", "Government notices (RFE / NTA)", "Filing receipts"],
    "consumer": ["Purchase invoice / receipt", "Warranty terms", "Merchant correspondence"],
    "civil_rights": ["Incident chronology", "Written complaints or policies", "Witness contacts"],
    "business": ["Executed agreement / SOW", "Unpaid invoices", "Formal breach notices"],
    "other": ["Relevant correspondence", "Signed agreements", "Chronological summary"],
}


def _heuristic_triage(description: str, jurisdiction: str = "") -> dict:
    lower = (description or "").lower()
    domain_scores: Dict[str, int] = {}
    matched_terms: Dict[str, List[str]] = {}

    for domain, keywords in _DOMAIN_KEYWORDS.items():
        hits = [kw for kw in keywords if re.search(rf"\b{re.escape(kw)}\b", lower)]
        if hits:
            domain_scores[domain] = len(hits)
            matched_terms[domain] = hits

    if domain_scores:
        best_domain = max(domain_scores, key=lambda d: domain_scores[d])
        best_hits = domain_scores[best_domain]
        total_hits = sum(domain_scores.values())
        confidence = round(min(0.96, 0.55 + 0.12 * best_hits * (best_hits / max(1, total_hits))), 2)
    else:
        best_domain = "other"
        confidence = 0.45

    high_hits = [cue for cue in _HIGH_URGENCY_CUES if re.search(rf"\b{re.escape(cue)}\b", lower)]
    med_hits = [cue for cue in _MEDIUM_URGENCY_CUES if re.search(rf"\b{re.escape(cue)}\b", lower)]

    if high_hits:
        urgency = "high"
    elif med_hits:
        urgency = "medium"
    else:
        urgency = "low"

    word_count = len(re.findall(r"\w+", description or ""))
    complexity_score = min(
        100,
        20
        + len(domain_scores) * 12
        + len(high_hits) * 15
        + len(med_hits) * 6
        + min(25, word_count // 12),
    )
    if complexity_score >= 65:
        complexity_tier = "complex"
    elif complexity_score >= 38:
        complexity_tier = "moderate"
    else:
        complexity_tier = "simple"

    escalation_reasons: List[str] = []
    if best_domain in ("criminal", "immigration") and urgency == "high":
        escalation_reasons.append(f"Time-sensitive {best_domain} matter involving potential detention/removal risk")
    if urgency == "high" and high_hits:
        escalation_reasons.append(f"Urgent cues detected: {', '.join(high_hits[:3])}")
    if len(domain_scores) >= 2:
        escalation_reasons.append(f"Cross-domain overlap ({', '.join(sorted(domain_scores.keys())[:3])})")
    if complexity_score >= 70:
        escalation_reasons.append("High legal complexity score requires attorney review")

    return {
        "domain": best_domain,
        "confidence": confidence,
        "urgency": urgency,
        "complexity_score": complexity_score,
        "complexity_tier": complexity_tier,
        "needs_lawyer_escalation": bool(escalation_reasons),
        "escalation_reasons": escalation_reasons,
        "secondary_domains": [d for d in sorted(domain_scores, key=domain_scores.get, reverse=True) if d != best_domain][:2],
        "matched_signals": matched_terms.get(best_domain, []),
        "recommended_documents": _RECOMMENDED_DOCS.get(best_domain, _RECOMMENDED_DOCS["other"]),
        "jurisdiction": jurisdiction or "General",
        "source": "heuristic",
    }


def triage_issue(
    description: str,
    jurisdiction: str = "",
    use_ai: bool = False,
) -> dict:
    """Classify a legal issue's domain, urgency, complexity, and escalation needs."""
    baseline = _heuristic_triage(description, jurisdiction=jurisdiction)
    if not use_ai:
        return baseline

    prompt = (
        f"Classify this legal intake summary into JSON with keys "
        f"`domain` (one of {', '.join(config.LEGAL_DOMAINS)}), "
        f"`urgency` (high|medium|low), `summary` (1 sentence), "
        f"and `needs_lawyer_escalation` (bool).\n"
        f"Jurisdiction: {jurisdiction or 'General'}\n"
        f"Issue: {description}"
    )
    try:
        raw = chat([{"role": "user", "content": prompt}], max_tokens=250, temperature=0.1)
        parsed = parse_structured_json(raw)
        if isinstance(parsed, dict):
            if parsed.get("domain") in config.LEGAL_DOMAINS:
                baseline["domain"] = parsed["domain"]
                baseline["recommended_documents"] = _RECOMMENDED_DOCS.get(
                    baseline["domain"], _RECOMMENDED_DOCS["other"]
                )
            if parsed.get("urgency") in config.URGENCY_LEVELS:
                baseline["urgency"] = parsed["urgency"]
            if isinstance(parsed.get("needs_lawyer_escalation"), bool):
                baseline["needs_lawyer_escalation"] = (
                    baseline["needs_lawyer_escalation"] or parsed["needs_lawyer_escalation"]
                )
            if isinstance(parsed.get("summary"), str) and parsed["summary"].strip():
                baseline["ai_summary"] = parsed["summary"].strip()
            baseline["source"] = "hybrid_ai"
    except WatsonXError as exc:
        logger.warning("AI triage fallback to heuristic: %s", exc)

    return baseline
