"""Tests for PR #84: Thread-Safe TTL Cache Service & KB Invalidation."""

import json
import time

from services.cache_service import TTLCache


def test_ttl_cache_expiration_lru_and_prefix_invalidation():
    cache = TTLCache(max_size=2, default_ttl=5.0)
    cache.set("k1", {"v": 1}, ttl=0.05)
    assert cache.get("k1") == {"v": 1}
    time.sleep(0.08)
    assert cache.get("k1") is None

    cache.set("a:1", 1)
    cache.set("a:2", 2)
    # Access a:1 to keep it recently used, then insert b:1 -> evicts a:2
    assert cache.get("a:1") == 1
    cache.set("b:1", 3)
    assert cache.get("a:2") is None
    assert cache.get("a:1") == 1

    removed = cache.invalidate_prefix("a:")
    assert removed == 1
    assert cache.get("b:1") == 3
    assert cache.stats()["entries"] == 1


def test_kb_and_templates_caching_with_admin_invalidation(client, auth_headers, admin_headers):
    # Template endpoint populates cache cleanly
    t1 = client.get("/api/templates/intake", headers=auth_headers)
    assert t1.status_code == 200
    t2 = client.get("/api/templates/intake", headers=auth_headers)
    assert t2.status_code == 200
    assert t2.headers.get("X-Cache") == "HIT"

    # KB list MISS -> HIT -> invalidated by admin POST -> MISS with new record
    r1 = client.get("/api/knowledge", headers=auth_headers)
    assert r1.status_code == 200
    assert r1.headers.get("X-Cache") == "MISS"

    r2 = client.get("/api/knowledge", headers=auth_headers)
    assert r2.status_code == 200
    assert r2.headers.get("X-Cache") == "HIT"

    added = client.post(
        "/api/admin/knowledge",
        headers=admin_headers,
        data=json.dumps({
            "title": "Cache Busting Statute",
            "content": "Newly seeded statute content.",
            "domain": "housing",
        }),
        content_type="application/json",
    )
    assert added.status_code == 201

    r3 = client.get("/api/knowledge", headers=auth_headers)
    assert r3.status_code == 200
    assert r3.headers.get("X-Cache") == "MISS"
    assert any(d["title"] == "Cache Busting Statute" for d in r3.get_json()["docs"])
