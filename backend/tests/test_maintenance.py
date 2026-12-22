import uuid
from datetime import datetime, timedelta, timezone

from app import maintenance
from app.core import config
from app.database import SessionLocal
from app.models import AnalysisReport, AuditEvent, Incident, LogEntry, Metric


def test_cleanup_deletes_only_old_rows_and_keeps_open_incidents(client, user_factory, machine_factory, monkeypatch):
    user = user_factory()
    machine = machine_factory(user, activate=True)
    user_id = user["profile"]["id"]
    org_id = f"user_{user_id}"
    machine_id = uuid.UUID(machine["machine"]["id"])

    now = datetime.now(timezone.utc)
    old = now - timedelta(days=200)
    recent = now - timedelta(days=1)

    session = SessionLocal()
    try:
        session.add_all(
            [
                AuditEvent(organization_id=org_id, actor="a", message="cleanup-old", created_at=now - timedelta(days=400)),
                Metric(user_id=user_id, organization_id=org_id, machine_id=machine_id, service_name="cleanup-test", cpu=10, memory=10, created_at=old),
                Metric(user_id=user_id, organization_id=org_id, machine_id=machine_id, service_name="cleanup-test", cpu=10, memory=10, created_at=recent),
                LogEntry(user_id=user_id, organization_id=org_id, machine_id=machine_id, service_name="cleanup-test", level="info", message="cleanup-old", created_at=old),
                LogEntry(user_id=user_id, organization_id=org_id, machine_id=machine_id, service_name="cleanup-test", level="info", message="cleanup-new", created_at=recent),
                AnalysisReport(user_id=user_id, organization_id=org_id, machine_id=machine_id, service_name="cleanup-test", risk_level="healthy", risk_score=10, summary="cleanup-old", recommendation="r", created_at=old),
                AnalysisReport(user_id=user_id, organization_id=org_id, machine_id=machine_id, service_name="cleanup-test", risk_level="healthy", risk_score=10, summary="cleanup-new", recommendation="r", created_at=recent),
                Incident(user_id=user_id, organization_id=org_id, machine_id=machine_id, service_name="cleanup-test", title="cleanup-old-resolved", severity="warning", status="resolved", created_at=old, resolved_at=old),
                Incident(user_id=user_id, organization_id=org_id, machine_id=machine_id, service_name="cleanup-test", title="cleanup-new-resolved", severity="warning", status="resolved", created_at=recent, resolved_at=recent),
                Incident(user_id=user_id, organization_id=org_id, machine_id=machine_id, service_name="cleanup-test", title="cleanup-old-open", severity="warning", status="open", created_at=old),
            ]
        )
        session.commit()
    finally:
        session.close()

    monkeypatch.setattr(config, "METRICS_RETENTION_DAYS", 14)
    monkeypatch.setattr(config, "LOGS_RETENTION_DAYS", 30)
    monkeypatch.setattr(config, "REPORTS_RETENTION_DAYS", 30)
    monkeypatch.setattr(config, "INCIDENTS_RETENTION_DAYS", 180)

    dry_result = maintenance.run_cleanup(dry_run=True, now=now)
    assert dry_result == {"metrics": 1, "logs": 1, "reports": 1, "incidents": 1, "notifications": 0, "audit": 1, "uptime": 0}, dry_result

    session = SessionLocal()
    try:
        assert session.query(Metric).filter(Metric.service_name == "cleanup-test").count() == 2
        assert session.query(Incident).filter(Incident.title == "cleanup-old-resolved").count() == 1
    finally:
        session.close()

    result = maintenance.run_cleanup(now=now)
    assert result == {"metrics": 1, "logs": 1, "reports": 1, "incidents": 1, "notifications": 0, "audit": 1, "uptime": 0}, result

    session = SessionLocal()
    try:
        assert session.query(Metric).filter(Metric.service_name == "cleanup-test").count() == 1
        assert session.query(LogEntry).filter(LogEntry.message == "cleanup-old").count() == 0
        assert session.query(LogEntry).filter(LogEntry.message == "cleanup-new").count() == 1
        assert session.query(AnalysisReport).filter(AnalysisReport.summary == "cleanup-old").count() == 0
        assert session.query(AnalysisReport).filter(AnalysisReport.summary == "cleanup-new").count() == 1
        assert session.query(Incident).filter(Incident.title == "cleanup-old-resolved").count() == 0
        assert session.query(Incident).filter(Incident.title == "cleanup-new-resolved").count() == 1
        assert session.query(Incident).filter(Incident.title == "cleanup-old-open").count() == 1
    finally:
        session.close()


def test_cleanup_disabled_when_retention_is_zero(user_factory, monkeypatch):
    user_factory()
    monkeypatch.setattr(config, "METRICS_RETENTION_DAYS", 0)
    monkeypatch.setattr(config, "LOGS_RETENTION_DAYS", 0)
    monkeypatch.setattr(config, "REPORTS_RETENTION_DAYS", 0)
    monkeypatch.setattr(config, "INCIDENTS_RETENTION_DAYS", 0)
    result = maintenance.run_cleanup(now=datetime.now(timezone.utc))
    assert result == {"metrics": 0, "logs": 0, "reports": 0, "incidents": 0, "notifications": 0, "audit": 0, "uptime": 0}
