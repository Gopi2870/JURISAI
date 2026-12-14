"""Shared pytest fixtures for JURISAI test suite."""

import os
import tempfile
import pytest


# Ensure safe test defaults before importing app/config
_TEST_TMPDIR = tempfile.mkdtemp(prefix="jurisai_test_")
os.environ.setdefault("WATSONX_API_KEY", "test-api-key")
os.environ.setdefault("WATSONX_PROJECT_ID", "test-project-id")
os.environ.setdefault("SECRET_KEY", "test-secret-key-for-pytest-only-at-least-32-bytes")
os.environ["DATABASE_URL"] = f"sqlite:///{os.path.join(_TEST_TMPDIR, 'test_init.db')}"
os.environ["UPLOAD_FOLDER"] = os.path.join(_TEST_TMPDIR, "uploads")
os.environ["REPORTS_FOLDER"] = os.path.join(_TEST_TMPDIR, "reports")

import config  # noqa: E402
from app import create_app  # noqa: E402
from models import db  # noqa: E402


@pytest.fixture()
def app(tmp_path):
    """Create a fresh Flask app backed by a temporary SQLite database."""
    db_path = tmp_path / "test_legal_aid.db"
    upload_dir = tmp_path / "uploads"
    reports_dir = tmp_path / "reports"
    upload_dir.mkdir(exist_ok=True)
    reports_dir.mkdir(exist_ok=True)

    config.DATABASE_URL = f"sqlite:///{db_path}"
    config.UPLOAD_FOLDER = str(upload_dir)
    config.REPORTS_FOLDER = str(reports_dir)

    flask_app = create_app(
        "testing",
        config_overrides={
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{db_path}",
            "UPLOAD_FOLDER": str(upload_dir),
            "REPORTS_FOLDER": str(reports_dir),
        },
    )

    yield flask_app

    with flask_app.app_context():
        db.session.remove()
        db.drop_all()


@pytest.fixture()
def client(app):
    """Flask test client."""
    return app.test_client()


@pytest.fixture()
def user_token(client):
    """Register a standard citizen user and return JWT token."""
    resp = client.post(
        "/api/auth/signup",
        json={
            "email": "citizen@example.com",
            "password": "Password123!",
            "full_name": "Test Citizen",
            "role": "citizen",
        },
    )
    assert resp.status_code == 201
    return resp.get_json()["token"]


@pytest.fixture()
def auth_headers(user_token):
    """Authorization headers for a standard citizen user."""
    return {"Authorization": f"Bearer {user_token}"}


@pytest.fixture()
def admin_headers(client):
    """Login as seeded admin and return Authorization headers."""
    resp = client.post(
        "/api/auth/login",
        json={"email": "admin@legalaid.ai", "password": "Admin@1234"},
    )
    assert resp.status_code == 200
    token = resp.get_json()["token"]
    return {"Authorization": f"Bearer {token}"}
