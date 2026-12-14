"""Thread-safe sliding-window rate limiter for JURISAI API protection."""

import threading
import time
from collections import defaultdict, deque

from flask import current_app, g, jsonify, request


class SlidingWindowRateLimiter:
    """In-memory thread-safe sliding-window rate limiter."""

    def __init__(self, time_fn=None):
        self._buckets: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()
        self._time = time_fn or time.monotonic

    def check(self, key: str, limit: int, window_seconds: int) -> tuple[bool, int, int]:
        """Check and record a hit for *key*. Returns ``(allowed, remaining, reset_seconds)``."""
        now = self._time()
        cutoff = now - window_seconds
        with self._lock:
            dq = self._buckets[key]
            while dq and dq[0] <= cutoff:
                dq.popleft()
            if len(dq) >= limit:
                oldest = dq[0]
                reset_after = max(1, int(oldest + window_seconds - now) + 1)
                return False, 0, reset_after
            dq.append(now)
            remaining = max(0, limit - len(dq))
            reset_after = max(1, int(dq[0] + window_seconds - now) + 1)
            return True, remaining, reset_after

    def reset(self, key: str | None = None) -> None:
        with self._lock:
            if key is None:
                self._buckets.clear()
            else:
                self._buckets.pop(key, None)


_AUTH_SENSITIVE_PATHS = {
    "/api/auth/login",
    "/api/auth/signup",
    "/api/auth/forgot-password",
    "/api/auth/reset-password",
}


def register_rate_limiter(app) -> SlidingWindowRateLimiter:
    """Attach sliding-window rate limiting hooks and headers for ``/api/*`` routes."""
    limiter = SlidingWindowRateLimiter()
    app.extensions["rate_limiter"] = limiter

    @app.before_request
    def _enforce_rate_limit():
        if not request.path.startswith("/api/"):
            return None
        if not current_app.config.get("RATE_LIMIT_ENABLED", True):
            return None
        if request.path in ("/api/health", "/api/openapi.json", "/api/docs"):
            return None

        client_ip = request.headers.get("X-Forwarded-For", request.remote_addr or "unknown").split(",")[0].strip()
        is_auth_sensitive = request.path in _AUTH_SENSITIVE_PATHS
        limit = int(
            current_app.config.get("RATE_LIMIT_AUTH_PER_MIN", 20)
            if is_auth_sensitive
            else current_app.config.get("RATE_LIMIT_API_PER_MIN", 120)
        )
        bucket = f"{'auth' if is_auth_sensitive else 'api'}:{client_ip}"
        allowed, remaining, reset_after = limiter.check(bucket, limit=limit, window_seconds=60)
        g._rate_limit_meta = (limit, remaining, reset_after)
        if not allowed:
            resp = jsonify({
                "error": "Too many requests. Please slow down and retry shortly.",
                "code": "RATE_LIMIT_EXCEEDED",
            })
            resp.status_code = 429
            resp.headers["Retry-After"] = str(reset_after)
            resp.headers["X-RateLimit-Limit"] = str(limit)
            resp.headers["X-RateLimit-Remaining"] = "0"
            resp.headers["X-RateLimit-Reset"] = str(reset_after)
            return resp
        return None

    @app.after_request
    def _attach_rate_limit_headers(response):
        meta = getattr(g, "_rate_limit_meta", None)
        if meta is not None:
            limit, remaining, reset_after = meta
            response.headers.setdefault("X-RateLimit-Limit", str(limit))
            response.headers.setdefault("X-RateLimit-Remaining", str(remaining))
            response.headers.setdefault("X-RateLimit-Reset", str(reset_after))
        return response

    return limiter
