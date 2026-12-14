"""Initial smoke tests for JURISAI application."""


def test_health_endpoint(client):
    resp = client.get("/api/health")
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["status"] == "ok"
    assert "active_sessions" in data


def test_serve_ui(client):
    resp = client.get("/")
    assert resp.status_code == 200
    assert b"AI Legal Aid System" in resp.data


def test_signup_login_and_me(client):
    signup_resp = client.post(
        "/api/auth/signup",
        json={
            "email": "alice@example.com",
            "password": "StrongPassword123",
            "full_name": "Alice Doe",
        },
    )
    assert signup_resp.status_code == 201
    token = signup_resp.get_json()["token"]

    me_resp = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me_resp.status_code == 200
    assert me_resp.get_json()["user"]["email"] == "alice@example.com"


def test_seeded_admin_login(client, admin_headers):
    resp = client.get("/api/admin/analytics", headers=admin_headers)
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["total_users"] >= 1
