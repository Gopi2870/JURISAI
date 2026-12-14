"""Tests for PR #17: bounded LRU/TTL SessionStore."""

import time
from services.session_store import SessionStore


def test_session_store_lru_eviction():
    store = SessionStore(max_sessions=2, ttl_seconds=60)
    store.set("a", "orch-a")
    store.set("b", "orch-b")
    # Touch 'a' so 'b' becomes least-recently-used
    assert store.get("a") == "orch-a"
    store.set("c", "orch-c")

    assert store.get("b") is None
    assert store.get("a") == "orch-a"
    assert store.get("c") == "orch-c"
    assert store.count() == 2


def test_session_store_ttl_expiration(monkeypatch):
    now = [100.0]
    monkeypatch.setattr(time, "monotonic", lambda: now[0])

    store = SessionStore(max_sessions=5, ttl_seconds=10)
    store.set("s1", "orch-1")
    assert store.get("s1") == "orch-1"

    now[0] += 11.0
    assert store.get("s1") is None
    assert store.count() == 0
