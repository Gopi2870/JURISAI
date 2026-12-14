"""Tests for PR #56: Persistent Legal Assistant threads CRUD and chat persistence."""

from unittest.mock import patch


def test_assistant_threads_lifecycle_and_owner_isolation(client, auth_headers, admin_headers):
    # Create thread
    c_resp = client.post(
        "/api/assistant/threads",
        headers=auth_headers,
        json={"context": {"jurisdiction": "India", "domain": "housing"}},
    )
    assert c_resp.status_code == 201
    thread_id = c_resp.get_json()["thread"]["id"]

    # Post message with mocked assistant agent
    with patch("agents.legal_assistant_agent.chat", return_value="Check your state Rent Control Act."):
        m_resp = client.post(
            f"/api/assistant/threads/{thread_id}/messages",
            headers=auth_headers,
            json={"message": "Can a landlord evict without notice?"},
        )
    assert m_resp.status_code == 200
    m_data = m_resp.get_json()
    assert "Rent Control Act" in m_data["reply"]
    assert m_data["thread"]["message_count"] == 2
    assert m_data["thread"]["title"].startswith("Can a landlord")

    # Fetch list and detail
    l_resp = client.get("/api/assistant/threads", headers=auth_headers)
    assert l_resp.status_code == 200
    assert l_resp.get_json()["total"] == 1

    # Another user cannot read or delete the thread
    assert client.get(f"/api/assistant/threads/{thread_id}", headers=admin_headers).status_code == 404
    assert client.delete(f"/api/assistant/threads/{thread_id}", headers=admin_headers).status_code == 404

    # Owner deletes thread
    assert client.delete(f"/api/assistant/threads/{thread_id}", headers=auth_headers).status_code == 200
