"""Tests for PR #87: HTTP Gzip Compression, ETag Conditional Requests, and Cache-Control."""

import gzip
import json


def test_gzip_compression_for_large_json_responses(client):
    # /api/openapi.json is well over 1KB
    plain = client.get("/api/openapi.json")
    assert plain.status_code == 200
    assert "Content-Encoding" not in plain.headers
    plain_bytes = plain.get_data()
    assert len(plain_bytes) >= 1024

    gz = client.get("/api/openapi.json", headers={"Accept-Encoding": "gzip"})
    assert gz.status_code == 200
    assert gz.headers.get("Content-Encoding") == "gzip"
    assert "Accept-Encoding" in gz.headers.get("Vary", "")
    assert len(gz.get_data()) < len(plain_bytes)
    decompressed = gzip.decompress(gz.get_data())
    parsed = json.loads(decompressed.decode("utf-8"))
    assert "paths" in parsed


def test_etag_304_and_static_cache_control(client):
    first = client.get("/api/templates/languages")
    assert first.status_code == 200
    etag = first.headers.get("ETag")
    assert etag
    assert "max-age=" in first.headers.get("Cache-Control", "")

    not_mod = client.get("/api/templates/languages", headers={"If-None-Match": etag})
    assert not_mod.status_code == 304
    assert not_mod.get_data() == b""

    static_resp = client.get("/static/js/cases.js")
    assert static_resp.status_code == 200
    assert "max-age=3600" in static_resp.headers.get("Cache-Control", "")
