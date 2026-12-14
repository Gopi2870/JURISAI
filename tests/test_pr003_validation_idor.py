"""Tests for PR #3: IDOR protection and input validation fixes."""

import io


def _signup_and_headers(client, email):
    resp = client.post(
        "/api/auth/signup",
        json={"email": email, "password": "Password123!", "full_name": "User"},
    )
    assert resp.status_code == 201
    token = resp.get_json()["token"]
    return {"Authorization": f"Bearer {token}"}, resp.get_json()["user"]["id"]


def test_upload_document_blocks_idor_case_linking(client):
    h1, _ = _signup_and_headers(client, "owner@example.com")
    h2, _ = _signup_and_headers(client, "attacker@example.com")

    case_resp = client.post(
        "/api/cases",
        headers=h1,
        json={"title": "Private Employment Case", "case_type": "employment"},
    )
    assert case_resp.status_code == 201
    private_case_id = case_resp.get_json()["case"]["id"]

    upload_resp = client.post(
        "/api/documents/upload",
        headers=h2,
        data={
            "file": (io.BytesIO(b"test document content"), "notice.txt"),
            "case_id": private_case_id,
            "category": "notice",
        },
        content_type="multipart/form-data",
    )
    assert upload_resp.status_code == 404


def test_create_case_validates_domain_urgency_and_title(client, auth_headers):
    r1 = client.post(
        "/api/cases",
        headers=auth_headers,
        json={"title": "   ", "case_type": "employment"},
    )
    assert r1.status_code == 400

    r2 = client.post(
        "/api/cases",
        headers=auth_headers,
        json={"title": "Valid Title", "case_type": "invalid_domain"},
    )
    assert r2.status_code == 400

    r3 = client.post(
        "/api/cases",
        headers=auth_headers,
        json={"title": "Valid Title", "case_type": "housing", "urgency": "extreme"},
    )
    assert r3.status_code == 400


def test_update_case_validates_status_urgency_and_title(client, auth_headers):
    create_resp = client.post(
        "/api/cases",
        headers=auth_headers,
        json={"title": "Rent Dispute", "case_type": "housing"},
    )
    case_id = create_resp.get_json()["case"]["id"]

    assert client.patch(
        f"/api/cases/{case_id}", headers=auth_headers, json={"status": "bogus"}
    ).status_code == 400

    assert client.patch(
        f"/api/cases/{case_id}", headers=auth_headers, json={"urgency": "bogus"}
    ).status_code == 400

    assert client.patch(
        f"/api/cases/{case_id}", headers=auth_headers, json={"title": "  "}
    ).status_code == 400

    ok_resp = client.patch(
        f"/api/cases/{case_id}",
        headers=auth_headers,
        json={"title": "Updated Rent Dispute", "status": "pending", "urgency": "high"},
    )
    assert ok_resp.status_code == 200
    assert ok_resp.get_json()["case"]["status"] == "pending"


def test_admin_update_user_validates_role_and_blocks_self_lockout(client, admin_headers):
    me_resp = client.get("/api/auth/me", headers=admin_headers)
    admin_id = me_resp.get_json()["user"]["id"]

    assert client.patch(
        f"/api/admin/users/{admin_id}",
        headers=admin_headers,
        json={"is_active": False},
    ).status_code == 400

    assert client.patch(
        f"/api/admin/users/{admin_id}",
        headers=admin_headers,
        json={"role": "citizen"},
    ).status_code == 400

    _, uid = _signup_and_headers(client, "member@example.com")
    assert client.patch(
        f"/api/admin/users/{uid}",
        headers=admin_headers,
        json={"role": "invalid_role"},
    ).status_code == 400

    assert client.patch(
        f"/api/admin/users/{uid}",
        headers=admin_headers,
        json={"is_active": "not-a-bool"},
    ).status_code == 400

    ok = client.patch(
        f"/api/admin/users/{uid}",
        headers=admin_headers,
        json={"role": "lawyer", "is_active": False},
    )
    assert ok.status_code == 200
    assert ok.get_json()["user"]["role"] == "lawyer"
    assert ok.get_json()["user"]["is_active"] is False
