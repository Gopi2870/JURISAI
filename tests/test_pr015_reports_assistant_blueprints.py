"""Tests for PR #15: Reports and Assistant Blueprints."""

from unittest.mock import patch


def test_reports_and_assistant_blueprints_registered(app, client, auth_headers):
    assert "reports" in app.blueprints
    assert "assistant" in app.blueprints

    listed = client.get("/api/reports", headers=auth_headers)
    assert listed.status_code == 200
    assert listed.get_json()["reports"] == []

    with patch("watsonx_client.chat", return_value="Here are your consumer rights."):
        chat_resp = client.post(
            "/api/assistant/chat",
            headers=auth_headers,
            json={"messages": [{"role": "user", "content": "What are my return rights?"}]},
        )
    assert chat_resp.status_code == 200
    assert "consumer rights" in chat_resp.get_json()["reply"]

    bad_resp = client.post("/api/assistant/chat", headers=auth_headers, json={"messages": []})
    assert bad_resp.status_code == 400
