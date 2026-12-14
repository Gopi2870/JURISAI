"""ZIP Evidence Binder builder for complete downloadable case packages."""

import io
import json
import os
import zipfile
from datetime import datetime, timezone

from models import CaseNote
from services.storage_service import StorageError, resolve_safe_path


def build_case_binder_zip(case, upload_dir: str, markdown_summary: str) -> bytes:
    """Bundle case metadata, Markdown summary, draft, and attached evidence into a ZIP."""
    buf = io.BytesIO()
    docs = case.documents.all()
    notes = CaseNote.query.filter_by(case_id=case.id).order_by(CaseNote.created_at.asc()).all()
    reports = [r.to_dict() for r in case.reports.all()]

    case_json = {
        "case": case.to_dict(brief=False),
        "documents": [d.to_dict() for d in docs],
        "notes": [n.to_dict() for n in notes],
        "reports": reports,
        "packaged_at": datetime.now(timezone.utc).isoformat(),
    }

    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("case_summary.md", markdown_summary)
        zf.writestr("case_data.json", json.dumps(case_json, indent=2))
        if case.document and case.document.strip():
            zf.writestr("draft_document.txt", case.document)
        for idx, doc in enumerate(docs, 1):
            try:
                src_path = resolve_safe_path(upload_dir, doc.filename)
            except StorageError:
                continue
            if os.path.isfile(src_path):
                arc_name = f"evidence/{idx:02d}_{os.path.basename(doc.original_name or doc.filename)}"
                zf.write(src_path, arcname=arc_name)

    return buf.getvalue()
