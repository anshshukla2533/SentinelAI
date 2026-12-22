"""Routes for listing, reading, and updating incidents."""

from datetime import datetime, timedelta, timezone
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from .auth import get_current_user
from .core.time import utcnow
from .database import SessionLocal
from .incidents import add_event
from .models import AnalysisReport, Incident, IncidentEvent, LogEntry, Metric, User
from .notifications import deliver_pending, enqueue_incident
from .schemas import IncidentStatusUpdate
from .tenancy import get_incident_or_404, machine_for_org, tenant_clause

router = APIRouter()

INCIDENT_STATUSES = {"open", "investigating", "resolved"}
INCIDENT_SEVERITIES = {"critical", "warning", "info"}


@router.get("/incidents")
def get_incidents(
    current_user: User = Depends(get_current_user),
    status: str | None = None,
    severity: str | None = None,
    machine_id: UUID | None = None,
    service_id: int | None = None,
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
):
    if status and status not in INCIDENT_STATUSES:
        raise HTTPException(
            status_code=400,
            detail=f"Status must be one of: {', '.join(sorted(INCIDENT_STATUSES))}",
        )
    if severity and severity not in INCIDENT_SEVERITIES:
        raise HTTPException(
            status_code=400,
            detail=f"Severity must be one of: {', '.join(sorted(INCIDENT_SEVERITIES))}",
        )

    db = SessionLocal()
    try:
        machine = machine_for_org(db, current_user, machine_id)
        query = db.query(Incident).filter(tenant_clause(Incident, current_user))

        if status:
            query = query.filter(Incident.status == status)

        if severity:
            query = query.filter(Incident.severity == severity)
        if machine is not None:
            query = query.filter(Incident.machine_id == machine.id)
        if service_id is not None:
            query = query.filter(Incident.service_id == service_id)

        return (
            query.order_by(Incident.created_at.desc(), Incident.id.desc())
            .offset(offset)
            .limit(limit)
            .all()
        )
    finally:
        db.close()


@router.get("/incidents/{incident_id}")
def get_incident(incident_id: int, current_user: User = Depends(get_current_user)):
    db = SessionLocal()
    try:
        return get_incident_or_404(db, incident_id, current_user)
    finally:
        db.close()


@router.patch("/incidents/{incident_id}/status")
def update_incident_status(
    incident_id: int,
    status_update: IncidentStatusUpdate,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
):
    if status_update.status not in INCIDENT_STATUSES:
        raise HTTPException(
            status_code=400,
            detail=f"Status must be one of: {', '.join(sorted(INCIDENT_STATUSES))}",
        )

    db: Session = SessionLocal()
    try:
        incident = get_incident_or_404(db, incident_id, current_user)
        if incident.status != status_update.status:
            incident.status = status_update.status
            incident.resolved_at = utcnow() if incident.status == "resolved" else None
            label = {"open": "Reopened", "investigating": "Marked as investigating", "resolved": "Resolved"}
            event = add_event(db, incident, "status", f"{label[incident.status]}.", actor=current_user.email)
            event_type = {"investigating": "acknowledged", "resolved": "resolved"}.get(incident.status)
            if event_type:
                enqueue_incident(db, incident, event, event_type)
            db.commit()
            background_tasks.add_task(deliver_pending)

        return {
            "message": "Incident status updated successfully",
            "id": incident.id,
            "status": incident.status,
            "resolved_at": incident.resolved_at,
        }
    finally:
        db.close()


@router.get("/incidents/{incident_id}/context")
def get_incident_context(
    incident_id: int,
    window_minutes: int = 30,
    current_user: User = Depends(get_current_user),
):
    bounded_window = min(max(window_minutes, 1), 1440)
    db = SessionLocal()
    try:
        incident = get_incident_or_404(db, incident_id, current_user)
        window_start = incident.created_at - timedelta(minutes=bounded_window)
        window_end = incident.resolved_at or datetime.now(timezone.utc)

        def scoped(model):
            query = db.query(model).filter(
                tenant_clause(model, current_user),
                model.machine_id == incident.machine_id,
                model.created_at >= window_start,
                model.created_at <= window_end,
            )
            # An offline incident belongs to the whole machine, not to one service.
            if incident.source != "offline":
                query = query.filter(model.service_name == incident.service_name)
            return query

        metrics_query = scoped(Metric)
        logs_query = scoped(LogEntry)
        metrics = metrics_query.order_by(Metric.created_at.desc()).limit(500).all()[::-1]
        logs = logs_query.order_by(LogEntry.created_at.desc()).limit(200).all()
        report = (
            scoped(AnalysisReport)
            .filter(AnalysisReport.risk_level != "healthy")
            .order_by(AnalysisReport.id.desc())
            .first()
        )
        events = (
            db.query(IncidentEvent)
            .filter(IncidentEvent.incident_id == incident.id)
            .order_by(IncidentEvent.id)
            .all()
        )

        return {
            "incident": incident,
            "window_start": window_start,
            "window_end": window_end,
            "metrics_count": metrics_query.count(),
            "logs_count": logs_query.count(),
            "metrics": metrics,
            "logs": logs,
            "events": events,
            "report": report,
        }
    finally:
        db.close()
