"""Tests for PR #27: document contract review modal and compliance UI."""

from pathlib import Path


def test_document_modal_and_compliance_ui_present():
    html = Path("templates/index.html").read_text(encoding="utf-8")
    assert 'id="doc-action-modal"' in html
    assert 'id="dm-party-role"' in html
    assert 'id="dm-domain"' in html

    docs_js = Path("static/js/documents.js").read_text(encoding="utf-8")
    assert "prompt(" not in docs_js
    assert "openDocModal('contract'" in docs_js
    assert "openDocModal('compliance'" in docs_js
    assert "analysis.contract_review" in docs_js
    assert "analysis.compliance" in docs_js
