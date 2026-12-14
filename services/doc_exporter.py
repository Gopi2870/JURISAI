"""Export AI-drafted legal documents to DOCX, PDF, or TXT byte streams."""

import io
from xml.sax.saxutils import escape as xml_escape

from utils.validators import ValidationError

SUPPORTED_DRAFT_FORMATS = ("docx", "pdf", "txt")


def _export_docx(draft_text: str, title: str) -> bytes:
    from docx import Document as DocxDocument

    doc = DocxDocument()
    doc.add_heading(title or "Draft Legal Document", level=1)
    for line in (draft_text or "").splitlines():
        stripped = line.strip()
        if not stripped:
            doc.add_paragraph("")
        elif stripped.startswith("## "):
            doc.add_heading(stripped[3:], level=2)
        elif stripped.startswith("# "):
            doc.add_heading(stripped[2:], level=1)
        elif stripped.startswith("- "):
            doc.add_paragraph(stripped[2:], style="List Bullet")
        else:
            doc.add_paragraph(stripped)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _export_pdf(draft_text: str, title: str) -> bytes:
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import cm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

    buf = io.BytesIO()
    pdf = SimpleDocTemplate(buf, pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm, topMargin=2 * cm, bottomMargin=2 * cm)
    styles = getSampleStyleSheet()
    story = [Paragraph(xml_escape(title or "Draft Legal Document"), styles["Heading1"]), Spacer(1, 8)]
    for line in (draft_text or "").splitlines():
        stripped = line.strip()
        if not stripped:
            story.append(Spacer(1, 6))
        elif stripped.startswith("## "):
            story.append(Paragraph(xml_escape(stripped[3:]), styles["Heading2"]))
        elif stripped.startswith("# "):
            story.append(Paragraph(xml_escape(stripped[2:]), styles["Heading1"]))
        else:
            story.append(Paragraph(xml_escape(stripped), styles["Normal"]))
    pdf.build(story)
    return buf.getvalue()


def export_draft_bytes(draft_text: str, title: str, fmt: str = "txt") -> tuple[bytes, str, str]:
    """Render *draft_text* into ``(raw_bytes, mimetype, extension)``."""
    norm = (fmt or "txt").strip().lower()
    if norm not in SUPPORTED_DRAFT_FORMATS:
        raise ValidationError(
            f"Unsupported export format. Allowed: {', '.join(SUPPORTED_DRAFT_FORMATS)}",
            code="INVALID_EXPORT_FORMAT",
            field="format",
        )
    if norm == "docx":
        return (
            _export_docx(draft_text, title),
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "docx",
        )
    if norm == "pdf":
        return _export_pdf(draft_text, title), "application/pdf", "pdf"
    return (draft_text or "").encode("utf-8"), "text/plain; charset=utf-8", "txt"
