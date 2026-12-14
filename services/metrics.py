"""Thread-safe Prometheus text-format HTTP metrics collector and middleware."""

import threading
import time
from collections import defaultdict
from flask import g, request


_HISTOGRAM_BUCKETS = (0.01, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0)


class MetricsRegistry:
    """In-memory thread-safe HTTP counter and latency histogram registry."""

    def __init__(self):
        self._lock = threading.Lock()
        self._requests: dict[tuple[str, str, int], int] = defaultdict(int)
        self._errors: int = 0
        self._bucket_counts: dict[float, int] = {b: 0 for b in _HISTOGRAM_BUCKETS}
        self._latency_count: int = 0
        self._latency_sum: float = 0.0

    def observe(self, method: str, route: str, status: int, duration_seconds: float) -> None:
        dur = max(0.0, float(duration_seconds))
        with self._lock:
            self._requests[(method, route, int(status))] += 1
            if status >= 500:
                self._errors += 1
            self._latency_count += 1
            self._latency_sum += dur
            for bound in _HISTOGRAM_BUCKETS:
                if dur <= bound:
                    self._bucket_counts[bound] += 1

    def render_prometheus(self, active_sessions: int = 0) -> str:
        lines = [
            "# HELP jurisai_http_requests_total Total HTTP requests processed.",
            "# TYPE jurisai_http_requests_total counter",
        ]
        with self._lock:
            for (method, route, status), count in sorted(self._requests.items()):
                lines.append(
                    f'jurisai_http_requests_total{{method="{method}",route="{route}",status="{status}"}} {count}'
                )
            lines.extend([
                "# HELP jurisai_http_errors_total Total HTTP 5xx error responses.",
                "# TYPE jurisai_http_errors_total counter",
                f"jurisai_http_errors_total {self._errors}",
                "# HELP jurisai_http_request_duration_seconds Request latency histogram.",
                "# TYPE jurisai_http_request_duration_seconds histogram",
            ])
            for bound in _HISTOGRAM_BUCKETS:
                lines.append(
                    f'jurisai_http_request_duration_seconds_bucket{{le="{bound}"}} '
                    f"{self._bucket_counts[bound]}"
                )
            lines.append(
                f'jurisai_http_request_duration_seconds_bucket{{le="+Inf"}} {self._latency_count}'
            )
            lines.append(f"jurisai_http_request_duration_seconds_sum {self._latency_sum:.6f}")
            lines.append(f"jurisai_http_request_duration_seconds_count {self._latency_count}")
            lines.extend([
                "# HELP jurisai_active_sessions Currently active consultation sessions.",
                "# TYPE jurisai_active_sessions gauge",
                f"jurisai_active_sessions {int(active_sessions)}",
            ])
        return "\n".join(lines) + "\n"


def register_metrics(app) -> MetricsRegistry:
    """Attach HTTP request latency/status tracking hooks to *app*."""
    registry = MetricsRegistry()
    app.extensions["metrics_registry"] = registry

    @app.before_request
    def _metrics_start():
        g._metrics_t0 = time.perf_counter()

    @app.after_request
    def _metrics_record(response):
        t0 = getattr(g, "_metrics_t0", None)
        elapsed = (time.perf_counter() - t0) if t0 is not None else 0.0
        rule = request.url_rule.rule if request.url_rule else "unmatched"
        registry.observe(request.method, rule, response.status_code, elapsed)
        return response

    return registry
