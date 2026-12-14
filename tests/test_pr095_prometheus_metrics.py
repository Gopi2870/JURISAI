"""Tests for PR #95: Prometheus /api/metrics Observability Endpoint."""


def test_prometheus_metrics_records_requests_and_histograms(client):
    assert client.get("/api/health").status_code == 200
    assert client.get("/api/health/live").status_code == 200

    resp = client.get("/api/metrics")
    assert resp.status_code == 200
    assert "text/plain" in resp.mimetype
    text = resp.get_data(as_text=True)

    assert "jurisai_http_requests_total" in text
    assert 'route="/api/health"' in text
    assert "jurisai_http_request_duration_seconds_bucket" in text
    assert "jurisai_http_request_duration_seconds_count" in text
    assert "jurisai_active_sessions" in text
