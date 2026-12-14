"""PII Detection and Reversible Redaction Service for Legal Texts & Prompts."""

import re
from typing import Dict, Iterable, List, Optional, Tuple


_PII_PATTERNS: Tuple[Tuple[str, re.Pattern[str]], ...] = (
    ("EMAIL", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")),
    ("SSN", re.compile(r"\b\d{3}-\d{2}-\d{4}\b")),
    ("PAN", re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b")),
    ("CARD", re.compile(r"\b(?:\d{4}[-\s]?){3}\d{4}\b")),
    ("AADHAAR", re.compile(r"\b\d{4}\s\d{4}\s\d{4}\b")),
    ("PHONE", re.compile(r"(?<!\w)(?:\+?\d{1,3}[-.\s]?)?(?:\(?\d{3}\)?[-.\s]?)\d{3}[-.\s]?\d{4}(?!\w)")),
)

SUPPORTED_ENTITY_TYPES = frozenset(name for name, _ in _PII_PATTERNS)
SUPPORTED_MODES = frozenset({"token", "mask", "label"})


def _mask_value(entity_type: str, value: str) -> str:
    if entity_type == "EMAIL" and "@" in value:
        _, domain = value.split("@", 1)
        return f"***@{domain}"
    digits = re.sub(r"\D", "", value)
    if len(digits) >= 4:
        return "*" * max(4, len(digits) - 4) + digits[-4:]
    return "***"


def detect_pii(
    text: str,
    entity_types: Optional[Iterable[str]] = None,
) -> List[dict]:
    """Detect non-overlapping PII spans in ``text`` ordered by position."""
    if not text:
        return []

    allowed = (
        {str(t).upper() for t in entity_types} & SUPPORTED_ENTITY_TYPES
        if entity_types is not None
        else SUPPORTED_ENTITY_TYPES
    )

    matches: List[dict] = []
    occupied: List[Tuple[int, int]] = []

    for entity_type, pattern in _PII_PATTERNS:
        if entity_type not in allowed:
            continue
        for m in pattern.finditer(text):
            start, end = m.span()
            if any(not (end <= s or start >= e) for s, e in occupied):
                continue
            occupied.append((start, end))
            matches.append({
                "type": entity_type,
                "start": start,
                "end": end,
                "length": end - start,
                "value": m.group(0),
            })

    matches.sort(key=lambda item: item["start"])
    return matches


def redact_pii(
    text: str,
    mode: str = "token",
    entity_types: Optional[Iterable[str]] = None,
) -> dict:
    """Redact detected PII from ``text`` and return redaction metadata & restore map."""
    if mode not in SUPPORTED_MODES:
        raise ValueError(f"Unsupported redaction mode '{mode}'. Choose from {sorted(SUPPORTED_MODES)}.")

    content = text or ""
    entities = detect_pii(content, entity_types=entity_types)

    counts: Dict[str, int] = {}
    mapping: Dict[str, str] = {}
    output_parts: List[str] = []
    safe_entities: List[dict] = []
    cursor = 0

    for ent in entities:
        etype = ent["type"]
        counts[etype] = counts.get(etype, 0) + 1
        idx = counts[etype]

        if mode == "token":
            replacement = f"[{etype}_{idx}]"
            mapping[replacement] = ent["value"]
        elif mode == "label":
            replacement = f"[REDACTED_{etype}]"
        else:
            replacement = _mask_value(etype, ent["value"])

        output_parts.append(content[cursor:ent["start"]])
        output_parts.append(replacement)
        cursor = ent["end"]

        safe_entities.append({
            "type": etype,
            "start": ent["start"],
            "end": ent["end"],
            "replacement": replacement,
        })

    output_parts.append(content[cursor:])
    return {
        "redacted_text": "".join(output_parts),
        "entities": safe_entities,
        "counts": counts,
        "total_redacted": len(safe_entities),
        "mapping": mapping,
        "mode": mode,
    }


def restore_pii(redacted_text: str, mapping: Dict[str, str]) -> str:
    """Restore tokenized PII placeholders using the mapping produced by ``redact_pii``."""
    result = redacted_text or ""
    for placeholder, original in (mapping or {}).items():
        result = result.replace(placeholder, original)
    return result
