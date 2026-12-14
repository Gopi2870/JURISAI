"""Tests for PR #28: Admin panel role selector, analytics breakdown, and error feedback."""

from pathlib import Path


def test_admin_ui_supports_role_management_and_error_toasts():
    admin_js = Path("static/js/admin.js").read_text(encoding="utf-8")
    assert "async function changeUserRole" in admin_js
    assert "analytics.users_by_role" in admin_js
    assert "isSelf ? 'disabled" in admin_js
    assert "showToast('Role update failed:" in admin_js
