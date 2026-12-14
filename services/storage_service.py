"""Local file storage service with path-traversal protection."""

import os
import uuid
from werkzeug.utils import secure_filename


class StorageError(ValueError):
    """Raised when a storage path or file operation is invalid or unsafe."""


_MAGIC_PREFIXES: dict[str, tuple[bytes, ...]] = {
    "pdf": (b"%PDF-",),
    "png": (b"\x89PNG\r\n\x1a\n",),
    "jpg": (b"\xff\xd8\xff",),
    "jpeg": (b"\xff\xd8\xff",),
    "gif": (b"GIF87a", b"GIF89a"),
    "docx": (b"PK\x03\x04", b"PK\x05\x06"),
    "doc": (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1",),
}

_BLOCKED_EXECUTABLES = (b"MZ", b"\x7fELF", b"\xca\xfe\xba\xbe")


def sanitize_original_filename(filename: str, fallback_ext: str = "bin") -> str:
    """Sanitize a user-supplied filename using secure_filename with extension preservation."""
    cleaned = secure_filename(filename or "")
    if not cleaned:
        ext = (fallback_ext or "bin").lstrip(".").lower()
        return f"document.{ext}" if ext else "document"
    return cleaned[:255]


def validate_uploaded_file_content(file_storage, ext: str) -> None:
    """Validate uploaded file stream magic bytes match *ext* and are not empty/executable."""
    clean_ext = (ext or "").lower().lstrip(".")
    stream = file_storage.stream
    pos = stream.tell()
    try:
        header = stream.read(16)
    finally:
        stream.seek(pos)

    if not header:
        raise StorageError("Uploaded file is empty")
    if any(header.startswith(sig) for sig in _BLOCKED_EXECUTABLES):
        raise StorageError("Executable payloads are not permitted")

    if clean_ext == "txt":
        if b"\x00" in header:
            raise StorageError("Binary content is not valid for .txt files")
        return

    if clean_ext == "webp":
        if not (len(header) >= 12 and header[:4] == b"RIFF" and header[8:12] == b"WEBP"):
            raise StorageError("File content does not match .webp signature")
        return

    expected = _MAGIC_PREFIXES.get(clean_ext)
    if expected and not any(header.startswith(sig) for sig in expected):
        raise StorageError(f"File content does not match .{clean_ext} signature")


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
