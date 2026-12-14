"""Tests for PR #22: domain JS module split and signup role restriction."""

from pathlib import Path


def test_domain_js_modules_served_and_referenced(client):
    home = client.get("/")
    assert home.status_code == 200
    html = home.data.decode("utf-8")

    # Public signup should not expose admin self-registration
    assert 'data-role="admin"' not in html

    modules = ["api.js", "ui.js", "auth.js", "cases.js", "documents.js", "reports.js", "admin.js", "app.js"]
    for mod in modules:
        assert f"/static/js/{mod}" in html
        resp = client.get(f"/static/js/{mod}")
        assert resp.status_code == 200
        assert len(resp.data) > 50

    assert "downloadReport(" in Path("static/js/reports.js").read_text(encoding="utf-8")
