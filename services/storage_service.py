"""Local file storage service with path-traversal protection."""

import os
import uuid


class StorageError(ValueError):
    """Raised when a storage path or file operation is invalid or unsafe."""


def resolve_safe_path(base_dir: str, filename: str) -> str:
    """Resolve filename within base_dir, rejecting path traversal or absolute paths."""
    if not filename or "\x00" in filename:
        raise StorageError("Invalid filename")
    if os.path.isabs(filename) or os.path.sep in filename or "/" in filename:
        raise StorageError("Unsafe filename path")

    base_abs = os.path.abspath(base_dir)
    target_abs = os.path.abspath(os.path.join(base_abs, filename))
    if os.path.commonpath([base_abs, target_abs]) != base_abs:
        raise StorageError("Path escapes storage directory")
    return target_abs


def save_uploaded_file(file_storage, base_dir: str, ext: str) -> tuple[str, str, int]:
    """Save an uploaded Flask FileStorage safely and return (safe_name, full_path, size_bytes)."""
    clean_ext = (ext or "").lower().lstrip(".")
    if not clean_ext or not clean_ext.isalnum():
        raise StorageError("Invalid file extension")

    os.makedirs(base_dir, exist_ok=True)
    safe_name = f"{uuid.uuid4()}.{clean_ext}"
    save_path = resolve_safe_path(base_dir, safe_name)
    file_storage.save(save_path)
    file_size = os.path.getsize(save_path)
    return safe_name, save_path, file_size


def delete_stored_file(base_dir: str, filename: str) -> bool:
    """Delete a stored file safely if it exists. Returns True if deleted."""
    if not filename:
        return False
    try:
        target = resolve_safe_path(base_dir, filename)
    except StorageError:
        return False
    if os.path.exists(target) and os.path.isfile(target):
        os.remove(target)
        return True
    return False
