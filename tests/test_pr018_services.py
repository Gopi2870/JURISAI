"""Tests for PR #18: storage_service path safety and notification_service."""

import pytest

from services import notification_service
from services.storage_service import StorageError, delete_stored_file, resolve_safe_path


def test_storage_service_blocks_path_traversal(tmp_path):
    base = str(tmp_path / "uploads")
    with pytest.raises(StorageError):
        resolve_safe_path(base, "../secret.txt")
    with pytest.raises(StorageError):
        resolve_safe_path(base, "/etc/passwd")
    with pytest.raises(StorageError):
        resolve_safe_path(base, "sub/file.txt")

    safe = resolve_safe_path(base, "abc.pdf")
    assert safe.endswith("abc.pdf")


def test_storage_delete_stored_file(tmp_path):
    base = tmp_path / "uploads"
    base.mkdir()
    target = base / "doc.txt"
    target.write_text("hello", encoding="utf-8")

    assert delete_stored_file(str(base), "doc.txt") is True
    assert not target.exists()
    assert delete_stored_file(str(base), "../outside.txt") is False


def test_notification_service_crud(app, client, auth_headers):
    me = client.get("/api/auth/me", headers=auth_headers).get_json()["user"]
    uid = me["id"]

    with app.app_context():
        n = notification_service.create_notification(uid, "Test", "Hello", "info")
        assert notification_service.unread_count(uid) >= 1
        assert notification_service.mark_read(uid, n.id) is not None
        assert notification_service.mark_read(uid, "nonexistent") is None
        notification_service.mark_all_read(uid)
        assert notification_service.unread_count(uid) == 0
