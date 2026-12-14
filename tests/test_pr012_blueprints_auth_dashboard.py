"""Tests for PR #12: Auth and Dashboard Blueprint extraction."""


def test_blueprints_registered(app):
    assert "auth" in app.blueprints
    assert "dashboard" in app.blueprints


def test_dashboard_and_notifications_via_blueprint(client, auth_headers):
    dash = client.get("/api/dashboard", headers=auth_headers)
    assert dash.status_code == 200
    body = dash.get_json()
    assert body["stats"]["unread_notifications"] >= 1
    assert len(body["notifications"]) >= 1

    notif_id = body["notifications"][0]["id"]
    mark_one = client.patch(f"/api/notifications/{notif_id}/read", headers=auth_headers)
    assert mark_one.status_code == 200
    assert mark_one.get_json()["ok"] is True

    mark_all = client.post("/api/notifications/read-all", headers=auth_headers)
    assert mark_all.status_code == 200

    dash_after = client.get("/api/dashboard", headers=auth_headers)
    assert dash_after.get_json()["stats"]["unread_notifications"] == 0
