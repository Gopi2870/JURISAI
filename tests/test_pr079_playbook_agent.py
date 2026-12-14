"""Tests for PR #79: Contract Playbook Benchmarking Agent."""

import io
import json

from agents.playbook_agent import benchmark_contract


def test_playbook_benchmark_identifies_risks_and_balanced_terms():
    risky_contract = (
        "Employment Agreement. Employee must give 120 days notice. "
        "Employee agrees to a non-compete restriction for 24 months. "
        "Employer may terminate this agreement immediately at any time without notice. "
        "Employee assumes unlimited liability and assigns all inventions."
    )
    res = benchmark_contract(risky_contract, contract_type="employment")
    assert res["playbook"] == "employment"
    assert res["fairness_score"] < 50
    assert res["grade"] == "D"
    assert res["critical_count"] >= 2

    balanced_contract = (
        "Mutual notice period of 30 days applies to both parties. "
        "Aggregate liability is capped at fees paid."
    )
    good = benchmark_contract(balanced_contract, contract_type="vendor")
    assert good["fairness_score"] >= 85
    assert good["grade"] == "A"


def test_playbook_check_endpoint(client, auth_headers):
    upload = client.post(
        "/api/documents/upload",
        headers=auth_headers,
        data={
            "doc_category": "contract",
            "file": (
                io.BytesIO(
                    b"Employer may terminate immediately at any time without notice. "
                    b"Employee agrees to a non-compete for 18 months."
                ),
                "offer.txt",
            ),
        },
        content_type="multipart/form-data",
    )
    assert upload.status_code == 201
    doc_id = upload.get_json()["document"]["id"]

    resp = client.post(
        f"/api/documents/{doc_id}/playbook-check",
        headers=auth_headers,
        data=json.dumps({"contract_type": "employment"}),
        content_type="application/json",
    )
    assert resp.status_code == 200
    pb = resp.get_json()["playbook"]
    assert pb["playbook"] == "employment"
    assert pb["critical_count"] >= 1
    assert any(f["clause"] == "Non-Compete Restriction" for f in pb["findings"])
