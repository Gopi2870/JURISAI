"""
Document Parser Agent — extracts text from uploaded files (PDF, DOCX, TXT, images)
and identifies the document category and key metadata.
"""

import logging
import os

from agents.utils import extract_json_block

logger = logging.getLogger(__name__)


def extract_text(file_path: str, file_ext: str) -> str:
    """
    Extract plain text from a file based on its extension.

    Returns:
        Extracted text string (or descriptive fallback if extraction fails).
    """
    if not file_path or not os.path.exists(file_path):
        return "[File not found]"

    ext = (file_ext or "").lower().lstrip(".")

    try:
        if ext == "txt":
            with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                return f.read()

        if ext == "pdf":
            try:
                try:
                    from pypdf import PdfReader
                except ImportError:
                    from PyPDF2 import PdfReader
                with open(file_path, "rb") as f:
                    reader = PdfReader(f)
                    pages = [p.extract_text() or "" for p in reader.pages]
                    return "\n".join(pages).strip()
            except Exception as exc:
                logger.warning("PDF extraction failed for %s: %s", file_path, exc)
                return "[PDF text extraction failed]"

        if ext in ("docx", "doc"):
            try:
                from docx import Document
                doc = Document(file_path)
                parts = [p.text for p in doc.paragraphs if p.text.strip()]
                for table in doc.tables:
                    for row in table.rows:
                        cells = [c.text.strip() for c in row.cells if c.text.strip()]
                        if cells:
                            parts.append(" | ".join(cells))
                return "\n".join(parts)
            except Exception as exc:
                logger.warning("DOCX extraction failed for %s: %s", file_path, exc)
                return "[DOCX text extraction failed]"

        if ext in ("png", "jpg", "jpeg", "gif", "webp"):
            # Basic metadata only — OCR would require tesseract
            try:
                from PIL import Image
                with Image.open(file_path) as img:
                    return f"[Image file: {img.format}, {img.width}x{img.height}px, mode={img.mode}]"
            except Exception as exc:
                logger.warning("Image metadata extraction failed for %s: %s", file_path, exc)
                return "[Image metadata extraction failed]"

    except Exception as exc:
        logger.warning("Unexpected extraction error for %s: %s", file_path, exc)
        return f"[Extraction error: {exc}]"

    return "[Unsupported file type]"


def _normalize_risk_result(raw: dict) -> dict:
    """Normalize numeric risk score (0-100), tier label, clauses, and flags."""
    try:
        numeric = int(float(raw.get("risk_score_numeric", 50)))
    except (TypeError, ValueError):
        numeric = 50
    numeric = max(0, min(100, numeric))

    tier = str(raw.get("risk_score", "")).strip().lower()
    if tier not in ("low", "medium", "high"):
        if numeric <= 30:
            tier = "low"
        elif numeric <= 65:
            tier = "medium"
        else:
            tier = "high"

    clauses = raw.get("clauses")
    if not isinstance(clauses, list):
        clauses = []
    clauses = [c for c in clauses if isinstance(c, dict)]

    flags = raw.get("flags")
    if not isinstance(flags, list):
        flags = []
    flags = [str(f) for f in flags]

    return {
        "clauses": clauses,
        "risk_score": tier,
        "risk_score_numeric": numeric,
        "summary": str(raw.get("summary") or "No summary provided."),
        "flags": flags,
        "disclaimer": _disclaimer(),
    }


def analyse_document(extracted_text: str, doc_category: str) -> dict:
    """
    Use the WatsonX agent to analyse a document.

    Returns:
        {
          "clauses":    list of {name, text, risk_level},
          "risk_score": "low"|"medium"|"high",
          "risk_score_numeric": int 0-100,
          "summary":    str,
          "flags":      list of str,
          "disclaimer": str,
        }
    """
    import watsonx_client

    if not extracted_text or len(extracted_text.strip()) < 50:
        return {
            "clauses": [],
            "risk_score": "low",
            "risk_score_numeric": 0,
            "summary": "Insufficient text to analyse.",
            "flags": [],
            "disclaimer": _disclaimer(),
        }

    system_prompt = f"""You are an expert legal document analyst specialising in {doc_category} documents.

Analyse the provided document text and:
1. Identify key legal clauses present (Salary, Termination, NDA, Non-Compete, Arbitration,
   Obligations, Penalties, Liability, Indemnity, IP Assignment, Governing Law, Notice Period,
   Probation, Benefits, Confidentiality, Payment Terms).
2. For each clause found, assess its risk level: "low", "medium", or "high".
3. Calculate an overall risk score (0-100) where:
   0-30 = Low Risk, 31-65 = Medium Risk, 66-100 = High Risk.
4. Identify specific red flags or concerning provisions.

OUTPUT a JSON block wrapped in ```json ... ``` with this EXACT structure:
{{
  "clauses": [
    {{"name": "clause name", "text": "brief excerpt or description",
      "risk_level": "low|medium|high", "explanation": "why this risk level"}}
  ],
  "risk_score": "low|medium|high",
  "risk_score_numeric": <integer 0-100>,
  "summary": "2-3 sentence document summary",
  "flags": ["flag 1", "flag 2"]
}}

Be precise and objective. Focus on legally significant clauses."""

    # Truncate long documents to fit context
    text_sample = extracted_text[:4000] if len(extracted_text) > 4000 else extracted_text

    try:
        reply = watsonx_client.chat(
            [{"role": "user", "content": f"Analyse this {doc_category} document:\n\n{text_sample}"}],
            system_prompt=system_prompt,
            max_tokens=1500,
            temperature=0.1,
        )

        result = extract_json_block(reply)
        if result is not None:
            return _normalize_risk_result(result)
    except Exception as exc:
        logger.warning("Document analysis failed: %s", exc)

    return {
        "clauses": [],
        "risk_score": "medium",
        "risk_score_numeric": 50,
        "summary": "Analysis could not be completed automatically.",
        "flags": [],
        "disclaimer": _disclaimer(),
    }


def _disclaimer():
    return ("⚠️ This document analysis is for informational purposes only and does not "
            "constitute legal advice. Consult a qualified lawyer before relying on this analysis.")
