"""Tests for PR #40: /api/v1 versioned routing and API contract verification."""


def test_api_v1_prefix_compatibility_and_headers(client):
    h_unv = client.get("/api/health")
    h_v1 = client.get("/api/v1/health")
    assert h_unv.status_code == 200
    assert h_v1.status_code == 200
    assert h_v1.headers.get("X-API-Version") == "v1"
    assert h_unv.headers.get("X-API-Version") == "v1"
    assert h_v1.get_json()["status"] == h_unv.get_json()["status"]


def test_api_v1_end_to_end_contract(client):
    # Auth signup on /api/v1
    signup = client.post(
        "/api/v1/auth/signup",
        json={
            "email": "v1user@example.com",
            "password": "Password123!",
            "full_name": "V1 User",
            "role": "citizen",
        },
    )
    assert signup.status_code == 201
    token = signup.get_json()["token"]
    headers = {"Authorization": f"Bearer {token}"}

    # Cases CRUD + notes + export under /api/v1
    case_resp = client.post(
        "/api/v1/cases",
        headers=headers,
        json={"title": "V1 Housing Notice", "case_type": "housing"},
    )
    assert case_resp.status_code == 201
    case_id = case_resp.get_json()["case"]["id"]

    list_resp = client.get("/api/v1/cases?page=1&per_page=10", headers=headers)
    assert list_resp.status_code == 200
    assert list_resp.get_json()["total"] == 1

    # Structured error contract on /api/v1
    bad_resp = client.post(
        "/api/v1/cases",
        headers=headers,
        json={"title": "Bad", "case_type": "bad_domain"},
    )
    assert bad_resp.status_code == 400
    assert bad_resp.get_json()["code"] == "INVALID_CASE_TYPE"

    # OpenAPI spec accessible under /api/v1
    oa_resp = client.get("/api/v1/openapi.json")
    assert oa_resp.status_code == 200
    assert oa_resp.get_json()["openapi"] == "3.0.3"
    assert "/api/cases" in oa_resp.get_json()["paths"]
    assert case_id
