"""Tests for PR #49: Audit logging service and /api/admin/audit-logs query API."""


def test_audit_events_recorded_and_admin_queryable(client, auth_headers, admin_headers):
    # Trigger audit events: change password, logout, admin user update
    pw_resp = client.post(
        "/api/auth/change-password",
        headers=auth_headers,
        json={"current_password": "Password123!", "new_password": "NewPassword456!"},
    )
    assert pw_resp.status_code == 200

    # Non-admin cannot view audit logs
    assert client.get("/api/admin/audit-logs", headers=auth_headers).status_code == 403

    # Logout emits auth.logout
    assert client.post("/api/auth/logout", headers=auth_headers).status_code == 200

    # Admin fetches all audit logs
    all_logs = client.get("/api/admin/audit-logs", headers=admin_headers)
    assert all_logs.status_code == 200
    actions = {item["action"] for item in all_logs.get_json()["logs"]}
    assert "auth.login" in actions
    assert "auth.password_changed" in actions
    assert "auth.logout" in actions

    # Filtered by action
    filtered = client.get("/api/admin/audit-logs?action=auth.password_changed", headers=admin_headers)
    assert filtered.status_code == 200
    assert filtered.get_json()["total"] == 1
    assert filtered.get_json()["logs"][0]["resource_type"] == "user"
