"""Tests for PR #66: Statute of limitations & filing window calculator API."""


def test_limitation_calculator_endpoint_windows(client, auth_headers):
    # UK Employment Tribunal 89-day window -> critical with 15 days left
    uk_emp = client.post(
        "/api/tools/limitation-check",
        headers=auth_headers,
        json={
            "domain": "employment",
            "jurisdiction": "UK",
            "incident_date": "2026-01-01",
            "reference_date": "2026-03-16",
        },
    )
    assert uk_emp.status_code == 200
    d1 = uk_emp.get_json()
    assert d1["is_expired"] is False
    assert d1["urgency"] == "critical"
    assert d1["days_remaining"] == 15

    # Expired immigration 30-day appeal deadline
    expired = client.post(
        "/api/tools/limitation-check",
        headers=auth_headers,
        json={
            "domain": "immigration",
            "jurisdiction": "General",
            "incident_date": "2025-01-01",
            "reference_date": "2026-01-01",
        },
    )
    assert expired.status_code == 200
    assert expired.get_json()["is_expired"] is True
    assert expired.get_json()["urgency"] == "expired"

    # Bad date rejected
    bad = client.post(
        "/api/tools/limitation-check",
        headers=auth_headers,
        json={"domain": "consumer", "incident_date": "01-15-2026"},
    )
    assert bad.status_code == 400
    assert bad.get_json()["code"] == "INVALID_DATE"
