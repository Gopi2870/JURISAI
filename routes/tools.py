"""Legal utility tools Blueprint (/api/tools/*)."""

from datetime import date
from flask import Blueprint, jsonify

from auth import login_required
from routes.helpers import get_json_body
from services.limitation_calculator import calculate_limitation
from utils.validators import ValidationError, require_non_empty_str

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
