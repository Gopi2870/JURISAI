"""Tests for PR #61: Domain-specific intake templates API and frontend guidance hook."""

from pathlib import Path
import config


def test_intake_templates_endpoints_and_validation(client, auth_headers):
    all_resp = client.get("/api/templates/intake", headers=auth_headers)
    assert all_resp.status_code == 200
    data = all_resp.get_json()
    assert data["total"] == len(config.LEGAL_DOMAINS)

    emp = client.get("/api/templates/intake/employment", headers=auth_headers)
    assert emp.status_code == 200
    tpl = emp.get_json()["template"]
    assert tpl["domain"] == "employment"
    assert len(tpl["questions"]) >= 3
    assert len(tpl["recommended_evidence"]) >= 2

    bad = client.get("/api/templates/intake/maritime_piracy", headers=auth_headers)
    assert bad.status_code == 400
    assert bad.get_json()["code"] == "INVALID_DOMAIN"


def test_frontend_template_guidance_present():
    html = Path("templates/index.html").read_text(encoding="utf-8")
    js = Path("static/js/cases.js").read_text(encoding="utf-8")
    assert 'id="domain-template-hint"' in html
    assert "loadDomainTemplate" in js
    assert "/templates/intake/" in js
