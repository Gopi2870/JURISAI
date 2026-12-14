"""Legal Aid Directory and case resource matching Blueprint (/api/resources/*)."""

from flask import Blueprint, g, jsonify, request

from auth import login_required
from models import Case
from services.resource_matcher import match_resources

resources_bp = Blueprint("resources", __name__, url_prefix="/api/resources")


@resources_bp.route("", methods=["GET"])
@login_required
def list_resources():
    """Search and filter legal aid clinics, ombudsmen, and regulatory agencies."""
    domain = request.args.get("domain", "")
    jurisdiction = request.args.get("jurisdiction", "")
    q = request.args.get("q", "")
    matches = match_resources(domain=domain, jurisdiction=jurisdiction, query=q)
    return jsonify({"resources": matches, "total": len(matches)})


@resources_bp.route("/match/<case_id>", methods=["GET"])
@login_required
def match_case_resources(case_id):
    """Recommend legal aid organizations matched to an owned case's domain and jurisdiction."""
    case = Case.query.filter_by(id=case_id, user_id=g.current_user.id).first_or_404()
    matches = match_resources(domain=case.case_type, jurisdiction=case.country or "")
    return jsonify({
        "case_id": case.id,
        "domain": case.case_type,
        "jurisdiction": case.country,
        "resources": matches,
        "total": len(matches),
    })
