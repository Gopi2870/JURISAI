"""Case consultation workflow stage state-machine & transition validator."""

from utils.validators import ValidationError

CASE_STAGES: tuple[str, ...] = (
    "consultation_form",
    "intake",
    "research",
    "advice",
    "compliance",
    "document_choice",
    "complete",
)

_DEFAULT_NEXT: dict[str, str | None] = {
    "consultation_form": "intake",
    "intake": "research",
    "research": "advice",
    "advice": "compliance",
    "compliance": "document_choice",
    "document_choice": "complete",
    "complete": None,
}

VALID_STAGE_TRANSITIONS: dict[str, set[str]] = {
    "consultation_form": {"intake"},
    "intake": {"research", "advice", "document_choice"},
    "research": {"advice", "compliance", "document_choice"},
    "advice": {"compliance", "document_choice", "complete"},
    "compliance": {"document_choice", "complete"},
    "document_choice": {"complete", "intake"},
    "complete": {"intake", "document_choice"},
}


def next_stage_for(current_stage: str) -> str | None:
    """Return the default next workflow stage after *current_stage*, or None if terminal."""
    norm = (current_stage or "consultation_form").strip().lower()
    if norm not in _DEFAULT_NEXT:
        raise ValidationError(
            f"Unknown current stage '{norm}'",
            code="INVALID_STAGE",
            field="stage",
        )
    return _DEFAULT_NEXT[norm]


def validate_stage_transition(current_stage: str, target_stage: str) -> str:
    """Validate and return normalized *target_stage* from *current_stage*."""
    cur = (current_stage or "consultation_form").strip().lower()
    tgt = (target_stage or "").strip().lower()
    if tgt not in CASE_STAGES:
        raise ValidationError(
            f"Invalid stage '{tgt}'. Allowed: {', '.join(CASE_STAGES)}",
            code="INVALID_STAGE",
            field="stage",
        )
    if cur == tgt:
        return tgt
    allowed = VALID_STAGE_TRANSITIONS.get(cur, set())
    if tgt not in allowed:
        raise ValidationError(
            f"Cannot transition stage from '{cur}' to '{tgt}'",
            code="INVALID_STAGE_TRANSITION",
            field="stage",
        )
    return tgt
