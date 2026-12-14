"""Tests for PR #62: Document comparison and line-level diff engine."""

import io


def test_compare_raw_texts_and_uploaded_documents(client, auth_headers, admin_headers):
    # Raw text diff
    raw_resp = client.post(
        "/api/documents/compare",
        headers=auth_headers,
        json={
            "text_a": "Clause 1: Notice period is 30 days.\nClause 2: Salary is 5000.",
            "text_b": "Clause 1: Notice period is 60 days.\nClause 2: Salary is 5000.\nClause 3: Non-compete 12 months.",
        },
    )
    assert raw_resp.status_code == 200
    comp = raw_resp.get_json()["comparison"]
    assert comp["identical"] is False
    assert comp["stats"]["added"] == 2
    assert comp["stats"]["removed"] == 1
    assert "Clause 3: Non-compete 12 months." in comp["unified_diff"]

    # Upload two owned files and compare via IDs
    u1 = client.post(
        "/api/documents/upload",
        headers=auth_headers,
        data={"file": (io.BytesIO(b"Rent is 1000 per month.\nDeposit is 2000."), "lease_v1.txt")},
        content_type="multipart/form-data",
    ).get_json()["document"]["id"]
    u2 = client.post(
        "/api/documents/upload",
        headers=auth_headers,
        data={"file": (io.BytesIO(b"Rent is 1200 per month.\nDeposit is 2000."), "lease_v2.txt")},
        content_type="multipart/form-data",
    ).get_json()["document"]["id"]

    doc_resp = client.post(
        "/api/documents/compare",
        headers=auth_headers,
        json={"doc_a_id": u1, "doc_b_id": u2},
    )
    assert doc_resp.status_code == 200
    d_comp = doc_resp.get_json()["comparison"]
    assert d_comp["label_a"] == "lease_v1.txt"
    assert d_comp["label_b"] == "lease_v2.txt"
    assert d_comp["stats"]["added"] == 1

    # IDOR: another user cannot compare someone else's document IDs
    assert (
        client.post("/api/documents/compare", headers=admin_headers, json={"doc_a_id": u1, "doc_b_id": u2})
        .status_code == 404
    )
