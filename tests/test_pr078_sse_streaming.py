"""Tests for PR #78: SSE Streaming Chat Endpoints."""

import json


def _parse_sse_events(raw_text: str) -> list[tuple[str, dict]]:
    events = []
    for block in raw_text.strip().split("\n\n"):
        if not block.strip():
            continue
        event_name = "message"
        data_line = "{}"
        for line in block.splitlines():
            if line.startswith("event:"):
                event_name = line.split(":", 1)[1].strip()
            elif line.startswith("data:"):
                data_line = line.split(":", 1)[1].strip()
        events.append((event_name, json.loads(data_line)))
    return events


def test_case_chat_sse_stream(client, auth_headers, monkeypatch):
    monkeypatch.setattr(
        "watsonx_client.chat",
        lambda *_args, **_kwargs: "Could you share when your lease expires and whether written notice was given?",
    )

    create_resp = client.post(
        "/api/cases",
        headers=auth_headers,
        data=json.dumps({
            "title": "SSE Tenancy Case",
            "case_type": "housing",
            "country": "India",
            "description": "Landlord threatening lockout.",
        }),
        content_type="application/json",
    )
    case_id = create_resp.get_json()["case"]["id"]

    resp = client.post(
        f"/api/cases/{case_id}/chat/stream",
        headers=auth_headers,
        data=json.dumps({"message": "What are my rights?"}),
        content_type="application/json",
    )
    assert resp.status_code == 200
    assert resp.mimetype == "text/event-stream"

    events = _parse_sse_events(resp.get_data(as_text=True))
    names = [name for name, _ in events]
    assert names[0] == "stage"
    assert "chunk" in names
    assert names[-1] == "done"

    reconstructed = "".join(data["delta"] for name, data in events if name == "chunk")
    done_payload = events[-1][1]
    assert reconstructed == done_payload["reply"]


def test_assistant_chat_sse_stream(client, auth_headers, monkeypatch):
    monkeypatch.setattr(
        "agents.legal_assistant_agent.chat",
        lambda *_args, **_kwargs: "Under consumer protection rules, request a written refund timeline within 14 days.",
    )

    resp = client.post(
        "/api/assistant/chat/stream",
        headers=auth_headers,
        data=json.dumps({"messages": [{"role": "user", "content": "How do I claim a defective item refund?"}]}),
        content_type="application/json",
    )
    assert resp.status_code == 200
    assert resp.mimetype == "text/event-stream"

    events = _parse_sse_events(resp.get_data(as_text=True))
    assert events[0][0] == "start"
    assert events[-1][0] == "done"
    reconstructed = "".join(data["delta"] for name, data in events if name == "chunk")
    assert reconstructed == events[-1][1]["reply"]
