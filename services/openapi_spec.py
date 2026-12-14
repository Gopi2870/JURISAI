"""Dynamic OpenAPI 3.0.3 specification builder for JURISAI Flask endpoints."""

import re

_PARAM_RE = re.compile(r"<(?:[^:>]+:)?([^>]+)>")

_PUBLIC_PATHS = {
    "/api/health",
    "/api/openapi.json",
    "/api/docs",
    "/api/auth/signup",
    "/api/auth/login",
    "/api/auth/google",
    "/api/auth/forgot-password",
    "/api/auth/reset-password",
}


def _to_openapi_path(rule_path: str) -> str:
    return _PARAM_RE.sub(r"{\1}", rule_path)


def _infer_tag(path: str) -> str:
    parts = [p for p in path.split("/") if p]
    # Handle both /api/<tag> and /api/v1/<tag>
    if len(parts) >= 2 and parts[0] == "api":
        idx = 2 if parts[1] == "v1" and len(parts) >= 3 else 1
        return parts[idx].capitalize()
    return "General"


def build_openapi_spec(flask_app) -> dict:
    """Build an OpenAPI 3.0.3 specification dictionary from registered Flask routes."""
    paths: dict = {}

    for rule in sorted(flask_app.url_map.iter_rules(), key=lambda r: r.rule):
        if not rule.rule.startswith("/api/"):
            continue
        oa_path = _to_openapi_path(rule.rule)
        path_item = paths.setdefault(oa_path, {})

        view_fn = flask_app.view_functions.get(rule.endpoint)
        summary = (view_fn.__doc__ or "").strip().splitlines()[0] if (view_fn and view_fn.__doc__) else rule.endpoint
        tag = _infer_tag(rule.rule)
        params = [
            {
                "name": name,
                "in": "path",
                "required": True,
                "schema": {"type": "string"},
            }
            for name in _PARAM_RE.findall(rule.rule)
        ]

        is_public = oa_path in _PUBLIC_PATHS
        for method in sorted(rule.methods - {"HEAD", "OPTIONS"}):
            op: dict = {
                "operationId": f"{rule.endpoint}_{method.lower()}",
                "summary": summary,
                "tags": [tag],
                "responses": {
                    "200": {"description": "Successful response"},
                    "400": {
                        "description": "Validation or request error",
                        "content": {
                            "application/json": {
                                "schema": {"$ref": "#/components/schemas/ErrorResponse"},
                            }
                        },
                    },
                },
            }
            if params:
                op["parameters"] = params
            if not is_public:
                op["security"] = [{"bearerAuth": []}]
                op["responses"]["401"] = {"description": "Authentication required"}
            path_item[method.lower()] = op

    return {
        "openapi": "3.0.3",
        "info": {
            "title": "JURISAI Legal Aid Multi-Agent API",
            "version": "1.0.0",
            "description": "Production REST API for AI-assisted legal intake, research, advice, drafting, compliance, and document analysis.",
        },
        "servers": [{"url": "/"}],
        "components": {
            "securitySchemes": {
                "bearerAuth": {
                    "type": "http",
                    "scheme": "bearer",
                    "bearerFormat": "JWT",
                }
            },
            "schemas": {
                "ErrorResponse": {
                    "type": "object",
                    "required": ["error"],
                    "properties": {
                        "error": {"type": "string"},
                        "code": {"type": "string"},
                        "details": {"type": "object"},
                    },
                },
                "PaginationMeta": {
                    "type": "object",
                    "properties": {
                        "page": {"type": "integer"},
                        "per_page": {"type": "integer"},
                        "total": {"type": "integer"},
                        "pages": {"type": "integer"},
                        "has_next": {"type": "boolean"},
                        "has_prev": {"type": "boolean"},
                        "sort_by": {"type": "string"},
                        "order": {"type": "string", "enum": ["asc", "desc"]},
                    },
                },
            },
        },
        "paths": paths,
    }
