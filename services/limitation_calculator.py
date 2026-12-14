"""Statute of limitations and statutory filing-window estimation engine."""

from datetime import date, timedelta

import config
from utils.validators import ValidationError, validate_choice

# Baseline limitation periods in days by (domain, jurisdiction_key)
_LIMITATION_RULES: dict[tuple[str, str], dict] = {
    ("employment", "india"): {"days": 365 * 3, "basis": "Limitation Act 1963 / Industrial wage claim baseline"},
    ("employment", "us"): {"days": 365 * 2, "basis": "FLSA standard 2-year limitation window (3 years willful)"},
    ("employment", "uk"): {"days": 90 - 1, "basis": "UK Employment Tribunal 3-month less 1 day filing window"},
    ("consumer", "india"): {"days": 365 * 2, "basis": "Consumer Protection Act 2019 s.69 (2 years)"},
    ("consumer", "us"): {"days": 365 * 3, "basis": "General consumer statutory / fraud baseline (3 years)"},
    ("consumer", "uk"): {"days": 365 * 6, "basis": "Limitation Act 1980 contract/consumer baseline (6 years)"},
    ("housing", "india"): {"days": 365 * 3, "basis": "Tenancy & civil arrears limitation baseline (3 years)"},
    ("housing", "us"): {"days": 365 * 2, "basis": "State habitability / deposit claim baseline (2 years)"},
    ("housing", "uk"): {"days": 365 * 6, "basis": "Limitation Act 1980 housing disrepair baseline (6 years)"},
    ("business", "general"): {"days": 365 * 3, "basis": "Standard commercial contract breach baseline (3 years)"},
    ("civil_rights", "general"): {"days": 365 * 2, "basis": "Constitutional / civil rights statutory baseline (2 years)"},
    ("family", "general"): {"days": 365 * 1, "basis": "Expedited family & maintenance filing advisory (1 year)"},
    ("criminal", "general"): {"days": 365 * 3, "basis": "Criminal appeal / cognizable complaint general benchmark"},
    ("immigration", "general"): {"days": 30, "basis": "Typical administrative appeal/review window (30 days)"},
    ("other", "general"): {"days": 365 * 2, "basis": "General civil statutory filing baseline (2 years)"},
}


def _normalize_jurisdiction(jurisdiction: str | None) -> str:
    raw = (jurisdiction or "general").strip().lower()
    if "india" in raw:
        return "india"
    if "united states" in raw or raw in ("us", "usa"):
        return "us"
    if "united kingdom" in raw or raw in ("uk", "gb"):
        return "uk"
    return "general"


def calculate_limitation(
    domain: str,
    incident_date_str: str,
    jurisdiction: str = "general",
    reference_date: date | None = None,
) -> dict:
    """Compute estimated filing deadline, remaining days, and urgency tier."""
    dom = validate_choice(domain, config.LEGAL_DOMAINS, "domain")
    jur = _normalize_jurisdiction(jurisdiction)
    try:
        incident = date.fromisoformat((incident_date_str or "").strip()[:10])
    except ValueError as exc:
        raise ValidationError(
            "Invalid incident_date; expected YYYY-MM-DD",
            code="INVALID_DATE",
            field="incident_date",
        ) from exc

    ref = reference_date or date.today()
    rule = (
        _LIMITATION_RULES.get((dom, jur))
        or _LIMITATION_RULES.get((dom, "general"))
        or _LIMITATION_RULES[("other", "general")]
    )
    deadline = incident + timedelta(days=rule["days"])
    remaining = (deadline - ref).days
    is_expired = remaining < 0

    if is_expired:
        urgency = "expired"
    elif remaining <= 30:
        urgency = "critical"
    elif remaining <= 90:
        urgency = "warning"
    else:
        urgency = "ok"

    return {
        "domain": dom,
        "jurisdiction": jur,
        "incident_date": incident.isoformat(),
        "reference_date": ref.isoformat(),
        "limitation_days": rule["days"],
        "estimated_deadline": deadline.isoformat(),
        "days_remaining": remaining,
        "is_expired": is_expired,
        "urgency": urgency,
        "basis": rule["basis"],
        "disclaimer": (
            "General statutory estimate only. Tolling, court holidays, and local exceptions "
            "may shorten or extend filing windows — verify promptly with licensed counsel."
        ),
    }
