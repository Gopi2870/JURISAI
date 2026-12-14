"""Tests for PR #24: frontend 401 session expiry handling, upload helper, and validation."""

from pathlib import Path


def test_api_js_handles_401_session_expiry_and_upload():
    api_js = Path("static/js/api.js").read_text(encoding="utf-8")
    assert "_handleSessionExpired" in api_js
    assert "resp.status === 401" in api_js
    assert "async function apiUpload" in api_js

    docs_js = Path("static/js/documents.js").read_text(encoding="utf-8")
    assert "apiUpload('/documents/upload'" in docs_js


def test_auth_validation_and_admin_sidebar_reset():
    auth_js = Path("static/js/auth.js").read_text(encoding="utf-8")
    assert "function isValidEmailClient" in auth_js
    assert "sbAdmin.style.display = 'none'" in auth_js

    app_js = Path("static/js/app.js").read_text(encoding="utf-8")
    assert "isAdmin ? 'flex' : 'none'" in app_js
    assert "bindEnter('li-pass', doLogin)" in app_js
