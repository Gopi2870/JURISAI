"""Domain intake template endpoints (/api/templates/*)."""

from flask import Blueprint, jsonify

from auth import login_required
from services.cache_service import app_cache
from services.i18n import SUPPORTED_LANGUAGES, get_localized_disclaimer
from services.intake_templates import get_intake_template, list_intake_templates

templates_bp = Blueprint("templates", __name__, url_prefix="/api/templates")


@templates_bp.route("/intake", methods=["GET"])
@login_required
def get_all_intake_templates():
    """List intake guidance templates across all supported legal domains."""
    cached = app_cache.get("templates:intake:all")
    if cached is not None:
        resp = jsonify(cached)
        resp.headers["X-Cache"] = "HIT"
        return resp
    templates = list_intake_templates()
    payload = {"templates": templates, "total": len(templates)}
    app_cache.set("templates:intake:all", payload, ttl=300.0)
    resp = jsonify(payload)
    resp.headers["X-Cache"] = "MISS"
    return resp


@templates_bp.route("/intake/<domain>", methods=["GET"])
@login_required
def get_single_intake_template(domain):
    """Retrieve the intake questionnaire template for a specific legal domain."""
    key = f"templates:intake:{domain}"
    cached = app_cache.get(key)
    if cached is not None:
        resp = jsonify(cached)
        resp.headers["X-Cache"] = "HIT"
        return resp
    payload = {"template": get_intake_template(domain)}
    app_cache.set(key, payload, ttl=300.0)
    resp = jsonify(payload)
    resp.headers["X-Cache"] = "MISS"
    return resp


@templates_bp.route("/languages", methods=["GET"])
def get_supported_languages():
    """Return supported consultation languages and localized legal disclaimers."""
    cached = app_cache.get("templates:languages")
    if cached is not None:
        resp = jsonify(cached)
        resp.headers["X-Cache"] = "HIT"
        return resp
    payload = {
        "languages": list(SUPPORTED_LANGUAGES),
        "disclaimers": {lang: get_localized_disclaimer(lang) for lang in SUPPORTED_LANGUAGES},
    }
    app_cache.set("templates:languages", payload, ttl=300.0)
    resp = jsonify(payload)
    resp.headers["X-Cache"] = "MISS"
    return resp
