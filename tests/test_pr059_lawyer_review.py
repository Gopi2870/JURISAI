"""Tests for PR #59: Lawyer case review queue, detail view, and annotation workflow."""


def test_lawyer_case_review_workflow_and_rbac(client, auth_headers):
    # Citizen opens a case
    c_resp = client.post(
        "/api/cases",
        headers=auth_headers,
        json={"title": "Wrongful Termination", "case_type": "employment", "urgency": "high"},
    )
    assert c_resp.status_code == 201
    case_id = c_resp.get_json()["case"]["id"]

    # Citizens cannot access lawyer endpoints (403)
    assert client.get("/api/lawyer/cases", headers=auth_headers).status_code == 403
    assert (
        client.post(f"/api/lawyer/cases/{case_id}/review", headers=auth_headers, json={"review_note": "Nope"})
        .status_code == 403
    )

    # Register lawyer
    l_signup = client.post(
        "/api/auth/signup",
        json={
            "email": "counsel59@example.com",
            "password": "Password123!",
            "full_name": "Counsel Lee",
            "role": "lawyer",
        },
    )
    assert l_signup.status_code == 201
    lawyer_headers = {"Authorization": f"Bearer {l_signup.get_json()['token']}"}

    # Lawyer lists queue & inspects case
    q_resp = client.get("/api/lawyer/cases?domain=employment&urgency=high", headers=lawyer_headers)
    assert q_resp.status_code == 200
    assert q_resp.get_json()["total"] == 1

    d_resp = client.get(f"/api/lawyer/cases/{case_id}", headers=lawyer_headers)
    assert d_resp.status_code == 200
    assert d_resp.get_json()["case"]["title"] == "Wrongful Termination"

    # Lawyer submits public review & marks status complete
    rev = client.post(
        f"/api/lawyer/cases/{case_id}/review",
        headers=lawyer_headers,
        json={
            "review_note": "Strong statutory overtime claim; issue formal demand within 7 days.",
            "status": "complete",
            "is_internal": False,
        },
    )
    assert rev.status_code == 201
    rev_data = rev.get_json()
    assert rev_data["note"]["author_role"] == "lawyer"
    assert rev_data["case"]["status"] == "complete"

    # Client received a notification
    notifs = client.get("/api/dashboard", headers=auth_headers).get_json()["notifications"]
    assert any("Lawyer review posted" in n["title"] for n in notifs)
