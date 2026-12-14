"""Tests for PR #86: Background Task Queue and Async Report Generation."""

import json
import time

from models import Case, db
from services.task_queue import TaskQueue


def test_task_queue_lifecycle_and_owner_scoping():
    q = TaskQueue(max_workers=2)
    ok_id = q.submit(lambda x: {"sum": x + 1}, 41, owner_id="u1", job_type="math")
    err_id = q.submit(lambda: (_ for _ in ()).throw(RuntimeError("boom")), owner_id="u1", job_type="fail")

    deadline = time.time() + 3.0
    ok_job = q.get_job(ok_id, owner_id="u1")
    err_job = q.get_job(err_id, owner_id="u1")
    while time.time() < deadline and (
        ok_job["status"] in ("pending", "running") or err_job["status"] in ("pending", "running")
    ):
        time.sleep(0.02)
        ok_job = q.get_job(ok_id, owner_id="u1")
        err_job = q.get_job(err_id, owner_id="u1")

    assert ok_job["status"] == "completed"
    assert ok_job["result"] == {"sum": 42}
    assert q.get_job(ok_id, owner_id="other_user") is None

    assert err_job["status"] == "failed"
    assert "boom" in err_job["error"]


def test_async_report_generation_endpoint(client, auth_headers, admin_headers, monkeypatch):
    monkeypatch.setattr("agents.report_generator.generate_report_content", lambda **_kw: "Full Legal Aid Report")
    monkeypatch.setattr("agents.report_generator.generate_pdf", lambda *_a, **_kw: True)

    c_resp = client.post(
        "/api/cases",
        headers=auth_headers,
        data=json.dumps({"title": "Async Report Case", "case_type": "consumer", "country": "India"}),
        content_type="application/json",
    )
    case_id = c_resp.get_json()["case"]["id"]

    with client.application.app_context():
        case = db.session.get(Case, case_id)
        case.research = "Consumer Protection Act s.2"
        case.advice = "Request merchant refund in writing."
        db.session.commit()

    resp = client.post(f"/api/cases/{case_id}/report/async", headers=auth_headers)
    assert resp.status_code == 202
    job_id = resp.get_json()["job_id"]

    # Another user cannot inspect job status
    assert client.get(f"/api/jobs/{job_id}", headers=admin_headers).status_code == 404

    deadline = time.time() + 5.0
    status = "pending"
    job_body = {}
    while time.time() < deadline:
        poll = client.get(f"/api/jobs/{job_id}", headers=auth_headers)
        assert poll.status_code == 200
        job_body = poll.get_json()["job"]
        status = job_body["status"]
        if status in ("completed", "failed"):
            break
        time.sleep(0.05)

    assert status == "completed"
    assert job_body["result"]["report_id"]
