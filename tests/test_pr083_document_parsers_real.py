"""Tests for PR #83: Real PDF, DOCX, Image Extraction and Document Analysis Normalization."""

from docx import Document as DocxDocument
from PIL import Image
from reportlab.pdfgen import canvas

from agents.document_parser_agent import _normalize_risk_result, analyse_document, extract_text


def test_real_pdf_docx_and_image_extraction(tmp_path):
    # Real multi-page PDF via reportlab -> PyPDF2
    pdf_path = tmp_path / "lease_notice.pdf"
    c = canvas.Canvas(str(pdf_path))
    c.drawString(72, 720, "Page One: Tenancy Deposit Refund Clause")
    c.showPage()
    c.drawString(72, 720, "Page Two: 30 Day Mutual Notice Requirement")
    c.save()

    pdf_text = extract_text(str(pdf_path), "pdf")
    assert "Tenancy Deposit Refund Clause" in pdf_text
    assert "30 Day Mutual Notice Requirement" in pdf_text

    # Real DOCX with paragraphs and tables via python-docx
    docx_path = tmp_path / "employment_offer.docx"
    doc = DocxDocument()
    doc.add_paragraph("Executive Employment Offer Letter")
    tbl = doc.add_table(rows=2, cols=2)
    tbl.cell(0, 0).text = "Clause"
    tbl.cell(0, 1).text = "Value"
    tbl.cell(1, 0).text = "Notice Period"
    tbl.cell(1, 1).text = "60 Days"
    doc.save(str(docx_path))

    docx_text = extract_text(str(docx_path), ".docx")
    assert "Executive Employment Offer Letter" in docx_text
    assert "Notice Period | 60 Days" in docx_text

    # Real PNG image metadata extraction
    img_path = tmp_path / "scan.png"
    Image.new("RGB", (120, 80), color="white").save(str(img_path))
    img_text = extract_text(str(img_path), "png")
    assert "120x80px" in img_text


def test_corrupted_files_and_risk_normalization(tmp_path, monkeypatch):
    bad_pdf = tmp_path / "corrupt.pdf"
    bad_pdf.write_bytes(b"not a valid pdf header")
    assert extract_text(str(bad_pdf), "pdf") == "[PDF text extraction failed]"

    bad_docx = tmp_path / "corrupt.docx"
    bad_docx.write_bytes(b"not a valid zip docx")
    assert extract_text(str(bad_docx), "docx") == "[DOCX text extraction failed]"

    assert extract_text(str(tmp_path / "missing.txt"), "txt") == "[File not found]"
    assert extract_text(str(bad_pdf), "exe") == "[Unsupported file type]"

    # Risk normalization & short text / exception fallback
    low = _normalize_risk_result({"risk_score_numeric": "20", "clauses": "invalid"})
    assert low["risk_score"] == "low"
    assert low["clauses"] == []

    high = _normalize_risk_result({"risk_score_numeric": 85})
    assert high["risk_score"] == "high"

    short = analyse_document("too short", "contract")
    assert short["risk_score_numeric"] == 0

    monkeypatch.setattr("watsonx_client.chat", lambda *_a, **_kw: (_ for _ in ()).throw(RuntimeError("down")))
    fallback = analyse_document("Long enough legal agreement text " * 5, "contract")
    assert fallback["risk_score"] == "medium"
    assert fallback["risk_score_numeric"] == 50
