"""OpenAPI specification and interactive Swagger UI Blueprint (/api/openapi.json, /api/docs)."""

from flask import Blueprint, Response, current_app, jsonify

from services.openapi_spec import build_openapi_spec

docs_bp = Blueprint("docs", __name__, url_prefix="/api")

_SWAGGER_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>JURISAI API Documentation</title>
  <link rel="stylesheet" href="https://unpkg.com/swagger-ui-dist@5/swagger-ui.css">
</head>
<body>
  <div id="swagger-ui"></div>
  <script src="https://unpkg.com/swagger-ui-dist@5/swagger-ui-bundle.js"></script>
  <script>
    window.onload = function() {
      if (window.SwaggerUIBundle) {
        SwaggerUIBundle({ url: "/api/openapi.json", dom_id: "#swagger-ui" });
      }
    };
  </script>
</body>
</html>
"""


@docs_bp.route("/openapi.json", methods=["GET"])
def openapi_json():
    """Return the OpenAPI 3.0.3 JSON specification for JURISAI."""
    return jsonify(build_openapi_spec(current_app))


@docs_bp.route("/docs", methods=["GET"])
def api_docs():
    """Serve interactive Swagger UI API documentation."""
    return Response(_SWAGGER_HTML, mimetype="text/html; charset=utf-8")
