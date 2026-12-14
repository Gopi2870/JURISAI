"""Tests for PR #46: Upload magic-byte verification, executable rejection, and filename sanitization."""

import io


def test_upload_rejects_spoofed_magic_bytes_and_executables(client, auth_headers):
    # PE/MZ executable disguised as .txt
    exe_resp = client.post(
        "/api/documents/upload",
        headers=auth_headers,
        data={"file": (io.BytesIO(b"MZ\x90\x00evil binary"), "readme.txt")},
        content_type="multipart/form-data",
    )
    assert exe_resp.status_code == 400
    assert exe_resp.get_json()["code"] == "INVALID_FILE_CONTENT"

    # Plain HTML disguised as .pdf
    fake_pdf = client.post(
        "/api/documents/upload",
        headers=auth_headers,
        data={"file": (io.BytesIO(b"<script>alert(1)</script>"), "lease.pdf")},
        content_type="multipart/form-data",
    )
    assert fake_pdf.status_code == 400
    assert fake_pdf.get_json()["code"] == "INVALID_FILE_CONTENT"

    # Empty file rejected
    empty_resp = client.post(
        "/api/documents/upload",
        headers=auth_headers,
        data={"file": (io.BytesIO(b""), "empty.txt")},
        content_type="multipart/form-data",
    )
    assert empty_resp.status_code == 400
    assert empty_resp.get_json()["code"] == "INVALID_FILE_CONTENT"


def test_valid_pdf_signature_and_filename_sanitization(client, auth_headers):
    pdf_bytes = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\n%%EOF"
    resp = client.post(
        "/api/documents/upload",
        headers=auth_headers,
        data={"file": (io.BytesIO(pdf_bytes), "../../../../etc/My Contract (2026).pdf")},
        content_type="multipart/form-data",
    )
    assert resp.status_code == 201
    doc = resp.get_json()["document"]
    assert "/" not in doc["original_name"]
    assert ".." not in doc["original_name"]
    assert doc["original_name"].endswith(".pdf")
