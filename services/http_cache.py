"""HTTP response compression (gzip), ETag conditional caching, and Cache-Control headers."""

import gzip
import hashlib
from flask import request


_COMPRESSIBLE_TYPES = frozenset({
    "application/json",
    "text/html",
    "text/plain",
    "text/css",
    "application/javascript",
    "text/javascript",
})

_ETAG_PATHS = ("/api/openapi.json", "/api/templates/languages", "/api/templates/intake")
_MIN_GZIP_BYTES = 1024


def register_http_cache(app) -> None:
    """Attach gzip compression and cache/ETag headers on eligible responses."""

    @app.after_request
    def _apply_http_cache_and_compression(response):
        path = request.path or ""

        if path.startswith("/static/") and response.status_code == 200:
            response.headers["Cache-Control"] = "public, max-age=3600"
            return response

        if response.direct_passthrough or response.status_code != 200:
            return response

        if response.mimetype == "text/event-stream":
            return response

        # Conditional ETag support for read-only specification & reference endpoints
        if request.method == "GET" and path in _ETAG_PATHS:
            raw_body = response.get_data()
            etag = f'"{hashlib.sha256(raw_body).hexdigest()[:24]}"'
            response.headers["ETag"] = etag
            response.headers.setdefault("Cache-Control", "public, max-age=300")
            inm = (request.headers.get("If-None-Match") or "").strip()
            if inm == etag or inm == f"W/{etag}":
                response.set_data(b"")
                response.status_code = 304
                response.headers.pop("Content-Length", None)
                return response

        # Gzip compression for >= 1KB compressible payloads when client supports gzip
        accept_enc = (request.headers.get("Accept-Encoding") or "").lower()
        if (
            "gzip" in accept_enc
            and "Content-Encoding" not in response.headers
            and response.mimetype in _COMPRESSIBLE_TYPES
        ):
            raw_body = response.get_data()
            if len(raw_body) >= _MIN_GZIP_BYTES:
                compressed = gzip.compress(raw_body, compresslevel=6)
                if len(compressed) < len(raw_body):
                    response.set_data(compressed)
                    response.headers["Content-Encoding"] = "gzip"
                    response.headers["Content-Length"] = str(len(compressed))
                    vary = response.headers.get("Vary")
                    if not vary:
                        response.headers["Vary"] = "Accept-Encoding"
                    elif "accept-encoding" not in vary.lower():
                        response.headers["Vary"] = f"{vary}, Accept-Encoding"

        return response
