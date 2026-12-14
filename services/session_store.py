"""Thread-safe bounded LRU/TTL store for active orchestrator sessions."""

from collections import OrderedDict
import threading
import time
from typing import Any


class SessionStore:
    """Bounded, thread-safe in-memory LRU + TTL store for active case orchestrators."""

    def __init__(self, max_sessions: int = 500, ttl_seconds: float = 3600.0):
        self.max_sessions = max(1, max_sessions)
        self.ttl_seconds = max(1.0, float(ttl_seconds))
        self._items: OrderedDict[str, tuple[Any, float]] = OrderedDict()
        self._lock = threading.RLock()

    def _is_expired(self, expires_at: float, now: float) -> bool:
        return now >= expires_at

    def cleanup_expired(self) -> int:
        """Remove all expired sessions and return the count removed."""
        now = time.monotonic()
        removed = 0
        with self._lock:
            expired_keys = [k for k, (_, exp) in self._items.items() if self._is_expired(exp, now)]
            for key in expired_keys:
                self._items.pop(key, None)
                removed += 1
        return removed

    def get(self, sid: str) -> Any | None:
        """Retrieve an active session and refresh its LRU position and TTL."""
        now = time.monotonic()
        with self._lock:
            entry = self._items.get(sid)
            if entry is None:
                return None
            value, exp = entry
            if self._is_expired(exp, now):
                self._items.pop(sid, None)
                return None
            self._items.move_to_end(sid)
            self._items[sid] = (value, now + self.ttl_seconds)
            return value

    def set(self, sid: str, value: Any) -> None:
        """Store or update a session, evicting the oldest entry if at capacity."""
        now = time.monotonic()
        with self._lock:
            self.cleanup_expired()
            if sid in self._items:
                self._items.move_to_end(sid)
            elif len(self._items) >= self.max_sessions:
                self._items.popitem(last=False)
            self._items[sid] = (value, now + self.ttl_seconds)

    def delete(self, sid: str) -> None:
        """Remove a session if present."""
        with self._lock:
            self._items.pop(sid, None)

    def count(self) -> int:
        """Return the number of non-expired active sessions."""
        with self._lock:
            self.cleanup_expired()
            return len(self._items)

    def clear(self) -> None:
        """Remove all sessions."""
        with self._lock:
            self._items.clear()
