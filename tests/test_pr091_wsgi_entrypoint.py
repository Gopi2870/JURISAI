"""Tests for PR #91: Production WSGI and Gunicorn Entrypoints."""

import importlib.util
from pathlib import Path


def test_wsgi_application_and_gunicorn_config():
    import wsgi

    assert wsgi.application is not None
    assert wsgi.app is wsgi.application
    client = wsgi.application.test_client()
    assert client.get("/api/health").status_code == 200

    root = Path(__file__).resolve().parent.parent
    spec = importlib.util.spec_from_file_location("gunicorn_conf", root / "gunicorn.conf.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    assert mod.worker_class == "gthread"
    assert mod.workers >= 2
    assert mod.threads >= 2
    assert mod.timeout >= 60

    reqs = (root / "requirements.txt").read_text(encoding="utf-8")
    assert "gunicorn" in reqs
    assert "waitress" in reqs
