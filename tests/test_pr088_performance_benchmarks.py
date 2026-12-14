"""Tests for PR #88: Concurrency Stress and Latency Benchmarks."""

from concurrent.futures import ThreadPoolExecutor
import time
from types import SimpleNamespace

from services.cache_service import TTLCache
from services.hybrid_retriever import rank_documents
from services.rate_limiter import SlidingWindowRateLimiter
from services.session_store import SessionStore


def test_concurrent_rate_limiter_session_store_and_cache_stress():
    limiter = SlidingWindowRateLimiter()
    allowed_count = 0

    def _hit_rate_limiter(_):
        ok, _, _ = limiter.check("shared-ip", limit=100, window_seconds=60)
        return 1 if ok else 0

    with ThreadPoolExecutor(max_workers=16) as pool:
        results = list(pool.map(_hit_rate_limiter, range(320)))
    allowed_count = sum(results)
    assert allowed_count == 100

    store = SessionStore(max_sessions=32, ttl_seconds=60.0)
    cache = TTLCache(max_size=32, default_ttl=60.0)

    def _rw_worker(idx: int):
        key = f"k-{idx % 48}"
        store.set(key, {"idx": idx})
        cache.set(key, idx)
        _ = store.get(key)
        _ = cache.get(key)

    t0 = time.perf_counter()
    with ThreadPoolExecutor(max_workers=12) as pool:
        list(pool.map(_rw_worker, range(600)))
    elapsed = time.perf_counter() - t0
    assert elapsed < 3.0
    assert len(store._items) <= 32
    assert cache.stats()["entries"] <= 32


def test_hybrid_retriever_latency_and_cached_endpoint_speed(client, auth_headers):
    corpus = [
        SimpleNamespace(
            id=f"doc-{i}",
            title=f"Tenancy and Wage Statute Section {i}",
            domain="housing" if i % 2 == 0 else "employment",
            jurisdiction="India",
            source_url=None,
            content=(
                f"Section {i} defines notice period rules, security deposit limits, "
                f"and statutory remedies for aggrieved parties in civil disputes. " * 3
            ),
        )
        for i in range(60)
    ]

    t0 = time.perf_counter()
    ranked = rank_documents("security deposit limits Section 24", corpus, domain="housing", top_k=5)
    rag_elapsed = time.perf_counter() - t0
    assert ranked
    assert ranked[0]["title"].startswith("Tenancy and Wage Statute Section 24")
    assert rag_elapsed < 1.0

    # Endpoint cache hit check
    first = client.get("/api/templates/intake", headers=auth_headers)
    assert first.status_code == 200
    second = client.get("/api/templates/intake", headers=auth_headers)
    assert second.status_code == 200
    assert second.headers.get("X-Cache") == "HIT"
