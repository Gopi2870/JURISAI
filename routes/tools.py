"""Legal utility tools Blueprint (/api/tools/*)."""

from datetime import date
from flask import Blueprint, jsonify

from auth import login_required
from routes.helpers import get_json_body
from services.limitation_calculator import calculate_limitation
from services.pii_redactor import SUPPORTED_ENTITY_TYPES, SUPPORTED_MODES, redact_pii
from utils.validators import ValidationError, require_non_empty_str, validate_choice

tools_bp = Blueprint("tools", __name__, url_prefix="/api/tools")


@tools_bp.route("/limitation-check", methods=["POST"])
@login_required
def limitation_check():
    """Calculate estimated statutory filing deadline for an incident date and domain."""
    data = get_json_body()
    domain = require_non_empty_str(data, "domain", max_len=50)
    incident_date = require_non_empty_str(data, "incident_date", max_len=30)
    jurisdiction = str(data.get("jurisdiction") or "general")

    ref_date = None
    if data.get("reference_date"):
        try:
            ref_date = date.fromisoformat(str(data["reference_date"]).strip()[:10])
        except ValueError as exc:
            raise ValidationError(
                "Invalid reference_date; expected YYYY-MM-DD",
                code="INVALID_DATE",
                field="reference_date",
            ) from exc

    result = calculate_limitation(
        domain=domain,
        incident_date_str=incident_date,
        jurisdiction=jurisdiction,
        reference_date=ref_date,
    )
    return jsonify(result)


@tools_bp.route("/redact-pii", methods=["POST"])
@login_required
def redact_pii_endpoint():
    """Detect and redact sensitive PII (email, phone, SSN, PAN, Aadhaar, card numbers)."""
    data = get_json_body()
    text = require_non_empty_str(data, "text", max_len=50000)
    mode = validate_choice(data.get("mode") or "token", sorted(SUPPORTED_MODES), "mode")

    entity_types = data.get("entity_types")
    if entity_types is not None:
        if not isinstance(entity_types, list) or not all(isinstance(t, str) for t in entity_types):
            raise ValidationError(
                "entity_types must be a list of entity type names",
                code="VALIDATION_ERROR",
                field="entity_types",
            )
        normalized = [t.strip().upper() for t in entity_types if t.strip()]
        invalid = [t for t in normalized if t not in SUPPORTED_ENTITY_TYPES]
        if invalid:
            raise ValidationError(
                f"Unsupported entity types: {', '.join(invalid)}",
                code="VALIDATION_ERROR",
                field="entity_types",
            )
        entity_types = normalized

    result = redact_pii(text, mode=mode, entity_types=entity_types)
    return jsonify(result)

