"""Tests for PR #8: document parser text extraction and risk score normalization."""

from unittest.mock import patch
from docx import Document as DocxDocument

from agents.document_parser_agent import analyse_document, extract_text


def test_extract_text_missing_file_and_txt(tmp_path):
    assert extract_text(str(tmp_path / "missing.txt"), "txt") == "[File not found]"

    txt_file = tmp_path / "sample.txt"
    txt_file.write_text("Employment agreement notice clause", encoding="utf-8")
    assert "Employment agreement" in extract_text(str(txt_file), "txt")


def test_extract_text_docx_includes_paragraphs_and_tables(tmp_path):
    docx_path = tmp_path / "contract.docx"
    doc = DocxDocument()
    doc.add_paragraph("Standard Employment Contract")
    table = doc.add_table(rows=1, cols=2)
    table.rows[0].cells[0].text = "Notice Period"
    table.rows[0].cells[1].text = "90 Days"
    doc.save(str(docx_path))

    extracted = extract_text(str(docx_path), "docx")
    assert "Standard Employment Contract" in extracted
    assert "Notice Period | 90 Days" in extracted


def test_extract_text_corrupt_pdf_returns_fallback(tmp_path):
    bad_pdf = tmp_path / "corrupt.pdf"
    bad_pdf.write_bytes(b"not a real pdf")
    assert extract_text(str(bad_pdf), "pdf") == "[PDF text extraction failed]"


def test_analyse_document_clamps_and_normalizes_risk_score():
    long_text = "This employment contract contains a 24-month worldwide non-compete clause. " * 3
    llm_reply = (
        "```json\n"
        '{"clauses": [{"name": "Non-Compete", "text": "24 months", "risk_level": "high"}], '
        '"risk_score": "extreme", "risk_score_numeric": 145, '
        '"summary": "Restrictive contract.", "flags": ["Overbroad non-compete"]}\n'
        "```"
    )
    with patch("watsonx_client.chat", return_value=llm_reply):
        result = analyse_document(long_text, "contract")

    assert result["risk_score_numeric"] == 100
    assert result["risk_score"] == "high"
    assert len(result["clauses"]) == 1
    assert result["flags"] == ["Overbroad non-compete"]
