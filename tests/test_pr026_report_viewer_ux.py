"""Tests for PR #26: Case & Report viewer UX toggles and draft download."""

from pathlib import Path


def test_report_viewer_toggles_and_draft_download():
    html = Path("templates/index.html").read_text(encoding="utf-8")
    assert "showConsultViewMode('chat')" in html
    assert "showConsultViewMode('report')" in html

    cases_js = Path("static/js/cases.js").read_text(encoding="utf-8")
    assert "function showConsultViewMode" in cases_js
    assert "function downloadDraftText" in cases_js
    assert "comp.applicable_laws" in cases_js
