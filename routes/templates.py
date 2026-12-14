"""Domain intake template endpoints (/api/templates/*)."""

from flask import Blueprint, jsonify

from auth import login_required
from services.i18n import SUPPORTED_LANGUAGES, get_localized_disclaimer
from services.intake_templates import get_intake_template, list_intake_templates

templates_bp = Blueprint("templates", __name__, url_prefix="/api/templates")


@templates_bp.route("/intake", methods=["GET"])
@login_required
def get_all_intake_templates():
    """List intake guidance templates across all supported legal domains."""
    templates = list_intake_templates()
    return jsonify({"templates": templates, "total": len(templates)})


@templates_bp.route("/intake/<domain>", methods=["GET"])
@login_required
def get_single_intake_template(domain):
    """Retrieve the intake questionnaire template for a specific legal domain."""
    return jsonify({"template": get_intake_template(domain)})


@templates_bp.route("/languages", methods=["GET"])
def get_supported_languages():
    """Return supported consultation languages and localized legal disclaimers."""
    return jsonify({
        "languages": list(SUPPORTED_LANGUAGES),
        "disclaimers": {lang: get_localized_disclaimer(lang) for lang in SUPPORTED_LANGUAGES},
    })
