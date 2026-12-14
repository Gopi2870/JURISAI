"""SQLAlchemy query consolidation, batch count preloading, and query-count instrumentation."""

from contextlib import contextmanager
from sqlalchemy import event, func

from models import CaseNote, Document, Report, db


def grouped_counts(column, *filters) -> dict[str, int]:
    """Return ``{group_value: count}`` using a single GROUP BY aggregate query."""
    query = db.session.query(column, func.count())
    for cond in filters:
        query = query.filter(cond)
    rows = query.group_by(column).all()
    return {str(key): int(cnt) for key, cnt in rows if key is not None}


def batch_case_resource_counts(case_ids: list[str]) -> dict[str, dict[str, int]]:
    """Preload document, report, and note counts for a list of case IDs in O(1) queries."""
    if not case_ids:
        return {}

    counts = {
        cid: {"document_count": 0, "report_count": 0, "note_count": 0}
        for cid in case_ids
    }

    doc_rows = (
        db.session.query(Document.case_id, func.count(Document.id))
        .filter(Document.case_id.in_(case_ids))
        .group_by(Document.case_id)
        .all()
    )
    for cid, cnt in doc_rows:
        if cid in counts:
            counts[cid]["document_count"] = int(cnt)

    rep_rows = (
        db.session.query(Report.case_id, func.count(Report.id))
        .filter(Report.case_id.in_(case_ids))
        .group_by(Report.case_id)
        .all()
    )
    for cid, cnt in rep_rows:
        if cid in counts:
            counts[cid]["report_count"] = int(cnt)

    note_rows = (
        db.session.query(CaseNote.case_id, func.count(CaseNote.id))
        .filter(CaseNote.case_id.in_(case_ids))
        .group_by(CaseNote.case_id)
        .all()
    )
    for cid, cnt in note_rows:
        if cid in counts:
            counts[cid]["note_count"] = int(cnt)

    return counts


@contextmanager
def track_sql_queries(engine):
    """Context manager yielding a list of executed SQL statements for N+1 regression checks."""
    executed: list[str] = []

    def _before_execute(_conn, _cursor, statement, _parameters, _context, _executemany):
        executed.append(statement)

    event.listen(engine, "before_cursor_execute", _before_execute)
    try:
        yield executed
    finally:
        event.remove(engine, "before_cursor_execute", _before_execute)
