"""Tests for PR #69: Dashboard analytics & insights aggregation endpoint."""

import json
from datetime import datetime, timedelta, timezone

from models import Case, CaseDeadline, Document, User, db


def test_dashboard_insights_aggregation(client, app, auth_headers):
    with app.app_context():
        u = User.query.filter_by(email="citizen@example.com").first()
        c1 = Case(
            user_id=u.id,
            title="C1",
            case_type="employment",
            urgency="high",
            status="active",
            compliance=json.dumps({"compliance_score": 80}),
        )
        c2 = Case(
            user_id=u.id,
            title="C2",
            case_type="housing",
            urgency="low",
            status="complete",
            compliance=json.dumps({"compliance_score": 60}),
        )
        db.session.add_all([c1, c2])
        db.session.flush()
        db.session.add(
            Document(
                user_id=u.id,
                case_id=c1.id,
                filename="x.txt",
                original_name="x.txt",
                file_type="txt",
                analysis=json.dumps({"risk_score": "high"}),
            )
        )
        now = datetime.now(timezone.utc)
        db.session.add(CaseDeadline(case_id=c1.id, user_id=u.id, title="Past", due_date=now - timedelta(days=2)))
        db.session.add(CaseDeadline(case_id=c1.id, user_id=u.id, title="Future", due_date=now + timedelta(days=5)))
        db.session.commit()

    resp = client.get("/api/dashboard/insights", headers=auth_headers)
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["total_cases"] == 2
    assert data["by_domain"] == {"employment": 1, "housing": 1}
    assert data["by_urgency"]["high"] == 1
    assert data["avg_compliance_score"] == 70.0
    assert data["high_risk_docs"] == 1
    assert data["pending_deadlines"] == 2
    assert data["overdue_deadlines"] == 1
