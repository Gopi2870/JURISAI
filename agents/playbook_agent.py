"""Contract Playbook Benchmarking Agent.

Evaluates contract clauses (notice period, non-compete duration, unilateral
termination, liability caps, auto-renewal, IP overreach) against standard legal
aid playbooks and generates a fairness score and negotiation recommendations.
"""

import logging
import re
from typing import Dict, List

from services.json_repair import parse_structured_json
from watsonx_client import WatsonXError, chat

logger = logging.getLogger(__name__)

SUPPORTED_PLAYBOOKS = ("employment", "lease", "nda", "vendor", "general")


def _extract_days(text: str, keyword_pattern: str) -> List[int]:
    pattern = re.compile(rf"{keyword_pattern}.{{0,40}}?(\d{{1,3}})\s*(?:calendar\s+)?days?", re.IGNORECASE)
    return [int(m.group(1)) for m in pattern.finditer(text)]


def _extract_months(text: str, keyword_pattern: str) -> List[int]:
    pattern = re.compile(rf"{keyword_pattern}.{{0,40}}?(\d{{1,2}})\s*months?", re.IGNORECASE)
    return [int(m.group(1)) for m in pattern.finditer(text)]


def benchmark_contract(
    text: str,
    contract_type: str = "general",
    use_ai: bool = False,
) -> dict:
    """Benchmark contract text against standard fairness and risk playbooks."""
    ptype = contract_type.lower().strip() if contract_type else "general"
    if ptype not in SUPPORTED_PLAYBOOKS:
        ptype = "general"

    content = text or ""
    lower = content.lower()
    findings: List[dict] = []
    penalty = 0

    # 1. Notice period balance
    notice_days = _extract_days(content, r"(?:notice|termination\s+notice)")
    if notice_days:
        max_days = max(notice_days)
        if max_days > 90:
            penalty += 15
            findings.append({
                "clause": "Notice Period",
                "status": "warning",
                "detail": f"Long notice requirement detected ({max_days} days vs <= 60 days standard).",
                "recommendation": "Negotiate mutual notice of 30-60 days.",
            })
        else:
            findings.append({
                "clause": "Notice Period",
                "status": "pass",
                "detail": f"Notice period ({max_days} days) falls within standard threshold.",
                "recommendation": "No change needed.",
            })

    # 2. Non-compete / restrictive covenant duration
    non_compete_months = _extract_months(content, r"non[-\s]?compete")
    if non_compete_months or "non-compete" in lower or "non compete" in lower:
        max_m = max(non_compete_months) if non_compete_months else 0
        if max_m >= 12 or ("perpetual" in lower and "non-compete" in lower):
            penalty += 22
            findings.append({
                "clause": "Non-Compete Restriction",
                "status": "critical",
                "detail": f"Overbroad post-termination restriction ({max_m or 'unspecified'} months).",
                "recommendation": "Limit non-compete to <= 6 months or replace with tailored non-solicitation.",
            })
        else:
            penalty += 5
            findings.append({
                "clause": "Non-Compete Restriction",
                "status": "warning",
                "detail": "Non-compete clause present; verify local statutory enforceability.",
                "recommendation": "Narrow geographic and competitive scope explicitly.",
            })

    # 3. Unilateral termination without cause / cure period
    if re.search(r"terminate\s+(?:this\s+agreement\s+)?(?:immediately\s+)?at\s+any\s+time\s+without\s+notice", lower):
        penalty += 18
        findings.append({
            "clause": "Unilateral Termination",
            "status": "critical",
            "detail": "Allows immediate termination without notice or cure window.",
            "recommendation": "Add a mutual 14-30 day written cure period for remediable breaches.",
        })

    # 4. Unlimited indemnification / liability cap check
    if "unlimited liability" in lower or (
        "indemnify" in lower and "cap" not in lower and "limit of liability" not in lower
    ):
        penalty += 18
        findings.append({
            "clause": "Indemnity & Liability Cap",
            "status": "critical",
            "detail": "Uncapped indemnity or unlimited liability exposure detected.",
            "recommendation": "Cap aggregate liability to fees paid in preceding 12 months and make indemnity mutual.",
        })
    elif "liability" in lower:
        findings.append({
            "clause": "Indemnity & Liability Cap",
            "status": "pass",
            "detail": "Liability limitation language detected.",
            "recommendation": "Confirm exclusions apply symmetrically to both parties.",
        })

    # 5. Auto-renewal lock-in
    if re.search(r"automatically\s+renew", lower) and "written notice" not in lower:
        penalty += 10
        findings.append({
            "clause": "Automatic Renewal",
            "status": "warning",
            "detail": "Automatic renewal clause without clear advance opt-out notice window.",
            "recommendation": "Require written renewal reminder 30 days prior to lock-in.",
        })

    # 6. Broad prior/personal IP assignment
    if ptype == "employment" and "all inventions" in lower and "outside working hours" not in lower:
        penalty += 12
        findings.append({
            "clause": "Intellectual Property Assignment",
            "status": "warning",
            "detail": "Broad IP assignment lacks carve-out for unrelated personal projects.",
            "recommendation": "Carve out inventions created outside work hours without company resources.",
        })

    if not findings:
        findings.append({
            "clause": "Baseline Terms",
            "status": "pass",
            "detail": "No high-risk playbook deviations matched in supplied text.",
            "recommendation": "Perform jurisdiction-specific counsel check prior to signing.",
        })

    fairness_score = max(0, min(100, 100 - penalty))
    if fairness_score >= 85:
        grade = "A"
    elif fairness_score >= 70:
        grade = "B"
    elif fairness_score >= 50:
        grade = "C"
    else:
        grade = "D"

    critical_count = sum(1 for f in findings if f["status"] == "critical")
    warning_count = sum(1 for f in findings if f["status"] == "warning")

    result: Dict[str, object] = {
        "playbook": ptype,
        "fairness_score": fairness_score,
        "grade": grade,
        "critical_count": critical_count,
        "warning_count": warning_count,
        "findings": findings,
        "source": "playbook_rules",
    }

    if use_ai:
        prompt = (
            f"Given a {ptype} contract with fairness score {fairness_score}/100 and findings "
            f"{findings}, respond in JSON with `negotiation_summary` (2 sentences max)."
        )
        try:
            raw = chat([{"role": "user", "content": prompt}], max_tokens=200, temperature=0.1)
            parsed = parse_structured_json(raw)
            if isinstance(parsed, dict) and isinstance(parsed.get("negotiation_summary"), str):
                result["negotiation_summary"] = parsed["negotiation_summary"].strip()
                result["source"] = "hybrid_playbook"
        except WatsonXError as exc:
            logger.warning("Playbook AI summary fallback: %s", exc)

    return result
