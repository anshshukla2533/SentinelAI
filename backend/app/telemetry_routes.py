"""Routes that read metrics, services, logs, and risk reports."""

from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from .audit import record
from .auth import get_current_user, get_db, require_admin, require_editor
from .baseline import baseline_for, describe
from .core.time import as_utc, utcnow
from .models import AnalysisReport, Incident, LogEntry, Machine, Metric, Service, User
from .schemas import ServiceLimitsUpdate
from .schemas.log import LOG_LEVELS
from .services import serialize_metric, serialize_service_summary
from .tenancy import get_report_or_404, get_service_or_404, machine_for_org, tenant_clause
from .thresholds import DEFAULTS, thresholds_for
from .workflow_routes import like_pattern

router = APIRouter()


@router.get("/metrics")
def get_metrics(
    current_user: User = Depends(get_current_user),
    service_name: str | None = None,
    hostname: str | None = None,
    machine_id: UUID | None = None,
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    machine = machine_for_org(db, current_user, machine_id)
    query = (
        db.query(Metric, Machine)
        .join(Machine, Metric.machine_id == Machine.id)
        .filter(
            Metric.organization_id == current_user.workspace_id,
            Machine.organization_id == current_user.workspace_id,
        )
    )

    if service_name:
        query = query.filter(Metric.service_name == service_name)

    if hostname:
        query = query.filter(Metric.hostname == hostname)
    if machine is not None:
        query = query.filter(Metric.machine_id == machine.id)

    rows = (
        query.order_by(Metric.created_at.desc(), Metric.id.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return [
        {
            **serialize_metric(metric),
            "machine_id": machine_row.id,
            "machine_name": machine_row.name,
            "machine_hostname": machine_row.hostname,
        }
        for metric, machine_row in rows
    ]


@router.get("/services")
def get_services(
    current_user: User = Depends(get_current_user),
    machine_id: UUID | None = None,
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    machine_filter = machine_for_org(db, current_user, machine_id)

    latest_metric_id = (
        db.query(Metric.id)
        .filter(
            tenant_clause(Metric, current_user),
            Metric.machine_id == Service.machine_id,
            Metric.service_name == Service.name,
        )
        .order_by(Metric.created_at.desc(), Metric.id.desc())
        .limit(1)
        .correlate(Service)
        .scalar_subquery()
    )

    incident_counts = (
        db.query(
            Incident.service_id.label("service_id"),
            func.count(Incident.id).label("open_count"),
        )
        .filter(
            tenant_clause(Incident, current_user),
            Incident.service_id.is_not(None),
            Incident.status.in_(["open", "investigating"]),
        )
        .group_by(Incident.service_id)
        .subquery()
    )

    query = (
        db.query(Service, Machine, Metric, func.coalesce(incident_counts.c.open_count, 0))
        .outerjoin(Machine, Machine.id == Service.machine_id)
        .outerjoin(Metric, Metric.id == latest_metric_id)
        .outerjoin(incident_counts, incident_counts.c.service_id == Service.id)
        .filter(tenant_clause(Service, current_user))
    )
    if machine_filter is not None:
        query = query.filter(Service.machine_id == machine_filter.id)

    rows = query.order_by(
        Service.last_seen_at.desc(),
        Service.created_at.desc(),
        Service.id.desc(),
    ).offset(offset).limit(limit).all()

    return [
        serialize_service_summary(
            service,
            latest_metric,
            int(open_count or 0),
            machine_row,
        )
        for service, machine_row, latest_metric, open_count in rows
    ]


@router.get("/services/{service_id}")
def get_service(
    service_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    service = get_service_or_404(db, service_id, current_user)
    latest_metric = (
        db.query(Metric)
        .filter(Metric.machine_id == service.machine_id, Metric.service_name == service.name)
        .order_by(Metric.created_at.desc(), Metric.id.desc())
        .first()
    )
    open_count = (
        db.query(Incident)
        .filter(Incident.service_id == service.id, Incident.status.in_(["open", "investigating"]))
        .count()
    )
    return {
        **serialize_service_summary(service, latest_metric, open_count, db.get(Machine, service.machine_id)),
        "default_limits": DEFAULTS._asdict(),
        "runbook": service.runbook,
        "adaptive": {"enabled": service.adaptive, **describe(baseline_for(db, service, utcnow()))} if latest_metric else None,
    }


@router.put("/services/{service_id}/limits")
def update_service_limits(
    service_id: int,
    payload: ServiceLimitsUpdate,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    service = get_service_or_404(db, service_id, current_user)
    last_seen_at = service.last_seen_at
    for field, value in payload.model_dump().items():
        setattr(service, field, value)
    # The column updates itself on every write, but a settings change is not a sign of life.
    service.last_seen_at = last_seen_at
    flag_modified(service, "last_seen_at")
    limits = thresholds_for(service)
    summary = ", ".join(f"{name.replace('_', ' ')} {value}" for name, value in limits._asdict().items())
    record(db, current_user, f"Changed alert limits of {service.name}: {summary}")
    db.commit()
    return limits._asdict()


def incidents_during(db: Session, logs: list[LogEntry]) -> dict[int, int]:
    """Map each log to the newest incident of the same service that was active at that moment."""
    if not logs:
        return {}
    incidents = (
        db.query(Incident)
        .filter(
            Incident.machine_id.in_({log.machine_id for log in logs}),
            Incident.service_name.in_({log.service_name for log in logs}),
            Incident.created_at <= max(log.created_at for log in logs),
            or_(Incident.resolved_at.is_(None), Incident.resolved_at >= min(log.created_at for log in logs)),
        )
        .order_by(Incident.id)
        .all()
    )
    found = {}
    for log in logs:
        moment = as_utc(log.created_at)
        for incident in incidents:
            if (
                (incident.machine_id, incident.service_name) == (log.machine_id, log.service_name)
                and as_utc(incident.created_at) <= moment
                and (incident.resolved_at is None or moment <= as_utc(incident.resolved_at))
            ):
                found[log.id] = incident.id
    return found


@router.get("/logs")
def get_logs(
    current_user: User = Depends(get_current_user),
    service_name: str | None = None,
    hostname: str | None = None,
    level: str | None = None,
    q: str | None = Query(None, max_length=200),
    since: datetime | None = None,
    until: datetime | None = None,
    machine_id: UUID | None = None,
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    machine = machine_for_org(db, current_user, machine_id)
    query = (
        db.query(LogEntry, Machine)
        .join(Machine, LogEntry.machine_id == Machine.id)
        .filter(
            LogEntry.organization_id == current_user.workspace_id,
            Machine.organization_id == current_user.workspace_id,
        )
    )

    if service_name:
        query = query.filter(LogEntry.service_name == service_name)

    if hostname:
        query = query.filter(LogEntry.hostname == hostname)

    if level:
        normalized_level = level.strip().lower()
        if normalized_level not in LOG_LEVELS:
            raise HTTPException(
                status_code=400,
                detail=f"Level must be one of: {', '.join(sorted(LOG_LEVELS))}",
            )
        query = query.filter(LogEntry.level == normalized_level)

    if q and q.strip():
        query = query.filter(LogEntry.message.ilike(like_pattern(q.strip()), escape="\\"))

    if since:
        query = query.filter(LogEntry.created_at >= since)

    if until:
        query = query.filter(LogEntry.created_at <= until)
    if machine is not None:
        query = query.filter(LogEntry.machine_id == machine.id)

    rows = (
        query.order_by(LogEntry.created_at.desc(), LogEntry.id.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    incident_ids = incidents_during(db, [log for log, _ in rows])
    return [
        {
            "id": log.id,
            "service_name": log.service_name,
            "hostname": log.hostname,
            "level": log.level,
            "message": log.message,
            "source": log.source,
            "created_at": log.created_at,
            "machine_id": machine_row.id,
            "machine_name": machine_row.name,
            "machine_hostname": machine_row.hostname,
            "incident_id": incident_ids.get(log.id),
        }
        for log, machine_row in rows
    ]


@router.get("/reports")
def get_reports(
    current_user: User = Depends(get_current_user),
    service_name: str | None = None,
    machine_id: UUID | None = None,
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    machine = machine_for_org(db, current_user, machine_id)
    query = db.query(AnalysisReport).filter(tenant_clause(AnalysisReport, current_user))

    if service_name:
        query = query.filter(AnalysisReport.service_name == service_name)
    if machine is not None:
        query = query.filter(AnalysisReport.machine_id == machine.id)

    return (
        query.order_by(AnalysisReport.created_at.desc(), AnalysisReport.id.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )


@router.get("/reports/{report_id}")
def get_report(report_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return get_report_or_404(db, report_id, current_user)


@router.post("/reports/{report_id}/notification/sent")
def mark_report_notification_sent(
    report_id: int,
    current_user: User = Depends(require_editor),
    db: Session = Depends(get_db),
):
    report = get_report_or_404(db, report_id, current_user)

    report.notification_sent = 1
    db.commit()
    db.refresh(report)

    return {
        "message": "Report notification marked as sent",
        "id": report.id,
        "notification_sent": bool(report.notification_sent),
    }
