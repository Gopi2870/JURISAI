"""Tests for PR #94: Kubernetes-Style Liveness & Readiness Probes."""

from models import db


def test_liveness_and_readiness_probes_healthy_and_degraded(client, monkeypatch, tmp_path):
    live = client.get("/api/health/live")
    assert live.status_code == 200
    assert live.get_json()["status"] == "alive"

    ready = client.get("/api/health/ready")
    assert ready.status_code == 200
    body = ready.get_json()
    assert body["status"] == "ready"
    assert body["checks"] == {"database": "ok", "storage": "ok"}

    # Degraded storage check -> 503
    missing_dir = str(tmp_path / "nonexistent_dir")
    client.application.config["UPLOAD_FOLDER"] = missing_dir
    degraded_storage = client.get("/api/health/ready")
    assert degraded_storage.status_code == 503
    assert degraded_storage.get_json()["status"] == "degraded"
    assert degraded_storage.get_json()["checks"]["storage"].startswith("error:")

    # Restore storage and simulate DB failure -> 503
    valid_dir = tmp_path / "valid_uploads"
    valid_dir.mkdir()
    client.application.config["UPLOAD_FOLDER"] = str(valid_dir)
    monkeypatch.setattr(db.session, "execute", lambda *_a, **_kw: (_ for _ in ()).throw(RuntimeError("db down")))
    degraded_db = client.get("/api/health/ready")
    assert degraded_db.status_code == 503
    assert degraded_db.get_json()["status"] == "degraded"
    assert "RuntimeError" in degraded_db.get_json()["checks"]["database"]
