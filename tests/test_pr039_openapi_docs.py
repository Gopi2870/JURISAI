"""Tests for PR #39: OpenAPI 3.0.3 JSON spec and Swagger UI documentation endpoints."""


def test_openapi_json_contains_routes_and_schemas(client):
    resp = client.get("/api/openapi.json")
    assert resp.status_code == 200
    spec = resp.get_json()
    assert spec["openapi"] == "3.0.3"
    assert "JURISAI" in spec["info"]["title"]
    assert "bearerAuth" in spec["components"]["securitySchemes"]
    assert "ErrorResponse" in spec["components"]["schemas"]
    assert "PaginationMeta" in spec["components"]["schemas"]

    paths = spec["paths"]
    for expected in (
        "/api/health",
        "/api/auth/login",
        "/api/cases",
        "/api/cases/{case_id}/notes",
        "/api/cases/{case_id}/export",
        "/api/documents/{doc_id}/download",
        "/api/knowledge",
        "/api/reports",
    ):
        assert expected in paths


def test_swagger_docs_page_renders(client):
    resp = client.get("/api/docs")
    assert resp.status_code == 200
    html = resp.data.decode("utf-8")
    assert "JURISAI API Documentation" in html
    assert "/api/openapi.json" in html
