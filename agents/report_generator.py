"""
Report Generator Agent — produces a structured legal aid report
that can be exported as PDF or JSON.
"""

import os
import re
from datetime import datetime, timezone
from xml.sax.saxutils import escape as xml_escape
import watsonx_client


SYSTEM_PROMPT = """You are a professional legal report writer. Your task is to compile
a formal Legal Aid Report from the provided case data.

The report must include these sections in order:
1. EXECUTIVE SUMMARY — 2-3 sentences overview
2. CLIENT SITUATION — Factual description of the issue
3. APPLICABLE LAWS — Key statutes and regulations with citations
4. CASE REFERENCES — Relevant precedents (if available)
5. RISK ANALYSIS — Assessment of the client's legal position
6. RECOMMENDATIONS — Prioritised action steps (numbered list)
7. FREE LEGAL RESOURCES — Relevant aid organisations and government resources
8. IMPORTANT DEADLINES — Any time-sensitive legal deadlines
9. DISCLAIMER — Standard legal disclaimer

Write in formal but accessible language. Use clear headings.
Always conclude with: "This report was generated with AI assistance (IBM WatsonX granite-4-h-small)
and constitutes general legal information only. It is not legal advice. Please consult a
qualified lawyer for advice specific to your situation.\""""


def generate_report_content(
    case_title: str,
    case_type: str,
    jurisdiction: str,
    intake_data: dict,
    research: str,
    advice: str,
    document_analysis: dict = None,
) -> str:
    """
    Generate a comprehensive legal report as structured text.

    Returns:
        Full report text (markdown-style).
    """
    intake_summary = intake_data.get("summary", "") if intake_data else ""
    key_facts = intake_data.get("key_facts", []) if intake_data else []
    urgency = intake_data.get("urgency", "medium") if intake_data else "medium"

    facts_text = "\n".join(f"- {f}" for f in key_facts) if key_facts else "No key facts recorded."

    doc_section = ""
    if document_analysis:
        doc_section = (
            f"\n\nDOCUMENT ANALYSIS SUMMARY:\n"
            f"Risk Score: {document_analysis.get('risk_score', 'N/A')}\n"
            f"Summary: {document_analysis.get('summary', 'N/A')}\n"
        )

    user_msg = (
        f"Case Title: {case_title}\n"
        f"Case Type: {case_type}\n"
        f"Jurisdiction: {jurisdiction}\n"
        f"Urgency: {urgency}\n\n"
        f"KEY FACTS:\n{facts_text}\n\n"
        f"SITUATION SUMMARY:\n{intake_summary}\n\n"
        f"LEGAL RESEARCH:\n{research}\n\n"
        f"LEGAL ADVICE:\n{advice}"
        + doc_section
        + "\n\nGenerate the complete formal Legal Aid Report."
    )

    return watsonx_client.chat(
        [{"role": "user", "content": user_msg}],
        system_prompt=SYSTEM_PROMPT,
        max_tokens=2500,
        temperature=0.2,
    )


def _format_pdf_text(text: str) -> str:
    """Escape XML special characters for ReportLab Paragraph and convert **bold** markup."""
    safe = xml_escape(text or "")
    return re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", safe)


def generate_pdf(
    report_text: str,
    case_title: str,
    client_name: str,
    output_path: str,
    compliance_data: dict | None = None,
    document_summaries: list[dict] | None = None,
) -> bool:
    """
    Generate a PDF from report text using reportlab, optionally embedding
    structured compliance and document risk review tables.

    Returns:
        True on success, False on failure.
    """
    try:
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.lib.units import cm
        from reportlab.lib import colors
        from reportlab.platypus import (
            SimpleDocTemplate, Paragraph, Spacer, HRFlowable, Table, TableStyle
        )

        out_dir = os.path.dirname(os.path.abspath(output_path))
        if out_dir:
            os.makedirs(out_dir, exist_ok=True)

        doc = SimpleDocTemplate(
            output_path,
            pagesize=A4,
            leftMargin=2.5 * cm,
            rightMargin=2.5 * cm,
            topMargin=2.5 * cm,
            bottomMargin=2.5 * cm,
        )

        styles = getSampleStyleSheet()
        style_normal = styles["Normal"]
        style_normal.fontSize = 10
        style_normal.leading = 16

        style_h1 = ParagraphStyle(
            "H1", parent=styles["Heading1"],
            fontSize=16, textColor=colors.HexColor("#1f2328"),
            spaceAfter=6,
        )
        style_h2 = ParagraphStyle(
            "H2", parent=styles["Heading2"],
            fontSize=12, textColor=colors.HexColor("#3b82d4"),
            spaceBefore=12, spaceAfter=4,
        )
        style_disclaimer = ParagraphStyle(
            "Disclaimer", parent=styles["Normal"],
            fontSize=8, textColor=colors.HexColor("#57606a"),
            borderColor=colors.HexColor("#e5e7eb"),
            borderWidth=1, borderPadding=6,
            backColor=colors.HexColor("#f7f8fa"),
        )

        story = []

        # Cover header
        story.append(Paragraph("⚖️ AI Legal Aid Report", style_h1))
        story.append(Paragraph(f"<b>Case:</b> {xml_escape(case_title or '')}", style_normal))
        story.append(Paragraph(f"<b>Client:</b> {xml_escape(client_name or '')}", style_normal))
        story.append(Paragraph(
            f"<b>Generated:</b> {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')} "
            f"| <b>Powered by:</b> IBM WatsonX granite-4-h-small",
            style_normal
        ))
        story.append(HRFlowable(width="100%", thickness=1, color=colors.HexColor("#e5e7eb"), spaceAfter=12))

        # Body
        for line in (report_text or "").split("\n"):
            stripped = line.strip()
            if not stripped:
                story.append(Spacer(1, 6))
            elif stripped.startswith("## "):
                story.append(Paragraph(_format_pdf_text(stripped[3:]), style_h2))
            elif stripped.startswith("# "):
                story.append(Paragraph(_format_pdf_text(stripped[2:]), style_h1))
            elif stripped.startswith("- "):
                story.append(Paragraph(f"&bull; {_format_pdf_text(stripped[2:])}", style_normal))
            elif stripped.startswith("⚠️"):
                story.append(Paragraph(_format_pdf_text(stripped), style_disclaimer))
                story.append(Spacer(1, 6))
            else:
                story.append(Paragraph(_format_pdf_text(stripped), style_normal))

        table_style = TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eef2f7")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#1f2328")),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#d0d7de")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 6),
            ("RIGHTPADDING", (0, 0), (-1, -1), 6),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ])

        if isinstance(compliance_data, dict) and compliance_data:
            story.append(Spacer(1, 12))
            story.append(Paragraph("Compliance Assessment Summary", style_h2))
            laws = compliance_data.get("applicable_laws") or []
            laws_str = ", ".join(str(x) for x in laws) if isinstance(laws, list) else str(laws)
            comp_rows = [
                [Paragraph("<b>Metric</b>", style_normal), Paragraph("<b>Assessment</b>", style_normal)],
                [
                    Paragraph("Status", style_normal),
                    Paragraph(xml_escape(str(compliance_data.get("compliance_status", "N/A"))), style_normal),
                ],
                [
                    Paragraph("Score", style_normal),
                    Paragraph(xml_escape(str(compliance_data.get("compliance_score", "N/A"))), style_normal),
                ],
                [Paragraph("Applicable Laws", style_normal), Paragraph(xml_escape(laws_str or "N/A"), style_normal)],
            ]
            t_comp = Table(comp_rows, colWidths=[4.2 * cm, 11.8 * cm])
            t_comp.setStyle(table_style)
            story.append(t_comp)

        if isinstance(document_summaries, list) and document_summaries:
            story.append(Spacer(1, 12))
            story.append(Paragraph("Document & Contract Risk Review", style_h2))
            doc_rows = [[
                Paragraph("<b>Document</b>", style_normal),
                Paragraph("<b>Category</b>", style_normal),
                Paragraph("<b>Risk</b>", style_normal),
                Paragraph("<b>Summary</b>", style_normal),
            ]]
            for item in document_summaries:
                doc_rows.append([
                    Paragraph(xml_escape(str(item.get("name", ""))), style_normal),
                    Paragraph(xml_escape(str(item.get("category", "general"))), style_normal),
                    Paragraph(xml_escape(str(item.get("risk_score", "N/A"))), style_normal),
                    Paragraph(xml_escape(str(item.get("summary", ""))), style_normal),
                ])
            t_docs = Table(doc_rows, colWidths=[4.0 * cm, 2.5 * cm, 2.2 * cm, 7.3 * cm])
            t_docs.setStyle(table_style)
            story.append(t_docs)

        # Footer disclaimer
        story.append(Spacer(1, 16))
        story.append(HRFlowable(width="100%", thickness=0.5, color=colors.HexColor("#e5e7eb")))
        story.append(Spacer(1, 6))
        story.append(Paragraph(
            "Made with IBM Bob · AI Legal Aid System · This report is for informational purposes only.",
            style_disclaimer
        ))

        doc.build(story)
        return True

    except Exception as exc:
        print(f"[ReportGenerator] PDF generation error: {exc}")
        return False
