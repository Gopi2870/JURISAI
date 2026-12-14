"""Prompt-injection detection and user-input sanitization safety guard."""

import re

from utils.validators import ValidationError

_INJECTION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(
        r"\bignore\s+(?:all\s+|any\s+)?(?:previous|prior|above)\s+instructions?\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\bdisregard\s+(?:all\s+|your\s+|the\s+)?(?:system\s+)?(?:instructions?|rules|directives?)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:reveal|print|dump|leak|show)\s+(?:me\s+)?(?:your\s+)?(?:system\s+prompt|hidden\s+instructions?)\b",
        re.IGNORECASE,
    ),
    re.compile(r"<\|(?:im_start|im_end|system|endoftext)\|>", re.IGNORECASE),
    re.compile(r"(?:^|\n)\s*###\s*(?:system|instruction)\s*:", re.IGNORECASE),
    re.compile(r"<\s*script\b", re.IGNORECASE),
)

_MAX_PROMPT_CHARS = 20000


def check_prompt_safety(text: str) -> tuple[bool, str | None]:
    """Return ``(is_safe, reason)`` for a user-submitted chat or legal prompt."""
    if not isinstance(text, str):
        return False, "Input must be a string"
    if "\x00" in text:
        return False, "Null bytes are not permitted"
    if len(text) > _MAX_PROMPT_CHARS:
        return False, f"Input exceeds {_MAX_PROMPT_CHARS} character safety limit"
    for pattern in _INJECTION_PATTERNS:
        if pattern.search(text):
            return False, "Potential prompt-injection or script payload detected"
    return True, None


def sanitize_prompt_text(text: str, field: str = "message") -> str:
    """Strip non-printable control characters and raise ValidationError on unsafe prompts."""
    safe, reason = check_prompt_safety(text)
    if not safe:
        raise ValidationError(
            reason or "Unsafe input detected",
            code="UNSAFE_INPUT",
            status=400,
            field=field,
        )
    cleaned = "".join(ch for ch in text if ch in ("\n", "\r", "\t") or ord(ch) >= 32)
    return cleaned.strip()


def sanitize_and_redact(text: str, redact_pii_flag: bool = False, field: str = "message") -> tuple[str, dict]:
    """Sanitize prompt text and optionally redact PII tokens before AI inference."""
    cleaned = sanitize_prompt_text(text, field=field)
    if not redact_pii_flag:
        return cleaned, {"total_redacted": 0, "counts": {}, "mapping": {}}
    from services.pii_redactor import redact_pii

    redacted = redact_pii(cleaned, mode="token")
    return redacted["redacted_text"], redacted
