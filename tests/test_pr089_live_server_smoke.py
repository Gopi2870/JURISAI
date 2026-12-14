"""Tests for PR #89: Live Multi-Threaded WSGI Server HTTP Smoke Suite."""

import json
import threading
import urllib.request

from werkzeug.serving import make_server


def test_live_wsgi_http_roundtrip_smoke(app, monkeypatch):
    monkeypatch.setattr(
        "agents.legal_assistant_agent.chat",
        lambda *_a, **_kw: "Tenancy deposits must be refunded at lease termination.",
    )

    server = make_server("127.0.0.1", 0, app, threaded=True)
    port = server.server_port
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    base = f"http://127.0.0.1:{port}"
    try:
        # 1. Health check over real TCP HTTP
        with urllib.request.urlopen(f"{base}/api/health", timeout=5) as resp:
            assert resp.status == 200
            health = json.loads(resp.read().decode("utf-8"))
            assert health["status"] == "ok"

        # 2. Versioned OpenAPI spec + X-API-Version + ETag
        req = urllib.request.Request(f"{base}/api/v1/openapi.json")
        with urllib.request.urlopen(req, timeout=5) as resp:
            assert resp.status == 200
            assert resp.headers.get("X-API-Version") == "v1"
            spec = json.loads(resp.read().decode("utf-8"))
            assert "paths" in spec

        # 3. Signup -> Create Case -> Read Case over live HTTP
        signup_req = urllib.request.Request(
            f"{base}/api/v1/auth/signup",
            data=json.dumps({
                "email": "live_smoke@example.com",
                "password": "LiveUserPass123!",
                "full_name": "Live Smoke",
                "role": "citizen",
            }).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(signup_req, timeout=5) as resp:
            assert resp.status == 201
            token = json.loads(resp.read().decode("utf-8"))["token"]

        auth_hdr = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
        case_req = urllib.request.Request(
            f"{base}/api/v1/cases",
            data=json.dumps({"title": "Live TCP Case", "case_type": "housing", "country": "India"}).encode("utf-8"),
            headers=auth_hdr,
            method="POST",
        )
        with urllib.request.urlopen(case_req, timeout=5) as resp:
            assert resp.status == 201
            case_id = json.loads(resp.read().decode("utf-8"))["case"]["id"]

        list_req = urllib.request.Request(f"{base}/api/v1/cases", headers=auth_hdr)
        with urllib.request.urlopen(list_req, timeout=5) as resp:
            assert resp.status == 200
            cases = json.loads(resp.read().decode("utf-8"))["cases"]
            assert any(c["id"] == case_id for c in cases)

        # 4. Live SSE streaming endpoint over HTTP
        sse_req = urllib.request.Request(
            f"{base}/api/assistant/chat/stream",
            data=json.dumps({"messages": [{"role": "user", "content": "Deposit rules?"}]}).encode("utf-8"),
            headers=auth_hdr,
            method="POST",
        )
        with urllib.request.urlopen(sse_req, timeout=5) as resp:
            assert resp.status == 200
            assert "text/event-stream" in resp.headers.get("Content-Type", "")
            raw_sse = resp.read().decode("utf-8")
            assert "event: done" in raw_sse
            assert "Tenancy deposits" in raw_sse
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)
