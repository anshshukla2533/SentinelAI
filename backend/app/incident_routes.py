"""Routes for listing, reading, and updating incidents."""

from datetime import timedelta
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from .auth import get_current_user, get_db, require_editor
from .core.time import utcnow
from .export import incident_markdown
from .incidents import add_event
from .models import AnalysisReport, Incident, IncidentEvent, LogEntry, Machine, Metric, Service, User
from .notifications import deliver_pending, enqueue_incident
from .runbooks import steps_of
from .schemas import IncidentStatusUpdate
from .schemas.service import StepUpdate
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
    db: Session = Depends(get_db),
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


@router.get("/incidents/{incident_id}")
def get_incident(incident_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return get_incident_or_404(db, incident_id, current_user)


@router.patch("/incidents/{incident_id}/status")
def update_incident_status(
    incident_id: int,
    status_update: IncidentStatusUpdate,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(require_editor),
    db: Session = Depends(get_db),
):
    if status_update.status not in INCIDENT_STATUSES:
        raise HTTPException(
            status_code=400,
            detail=f"Status must be one of: {', '.join(sorted(INCIDENT_STATUSES))}",
        )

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


def load_context(db: Session, incident: Incident, current_user: User, window_minutes: int) -> dict:
    window_start = incident.created_at - timedelta(minutes=min(max(window_minutes, 1), 1440))
    window_end = incident.resolved_at or utcnow()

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
    service = db.get(Service, incident.service_id) if incident.service_id is not None else None
    return {
        "incident": incident,
        "window_start": window_start,
        "window_end": window_end,
        "metrics_count": metrics_query.count(),
        "logs_count": logs_query.count(),
        "metrics": metrics_query.order_by(Metric.created_at.desc()).limit(500).all()[::-1],
        "logs": logs_query.order_by(LogEntry.created_at.desc()).limit(200).all(),
        "events": (
            db.query(IncidentEvent)
            .filter(IncidentEvent.incident_id == incident.id)
            .order_by(IncidentEvent.id)
            .all()
        ),
        "report": (
            scoped(AnalysisReport)
            .filter(AnalysisReport.risk_level != "healthy")
            .order_by(AnalysisReport.id.desc())
            .first()
        ),
        "runbook": service.runbook if service else None,
        "steps": steps_of(service.runbook) if service else [],
        "on_status_page": bool(service and service.public_name),
    }


@router.get("/incidents/{incident_id}/context")
def get_incident_context(
    incident_id: int,
    window_minutes: int = 30,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return load_context(db, get_incident_or_404(db, incident_id, current_user), current_user, window_minutes)


@router.get("/incidents/{incident_id}/export")
def export_incident(
    incident_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    incident = get_incident_or_404(db, incident_id, current_user)
    context = load_context(db, incident, current_user, 30)
    assignee = db.get(User, incident.assignee_user_id) if incident.assignee_user_id else None
    markdown = incident_markdown(
        incident,
        machine_name=db.get(Machine, incident.machine_id).name,
        assignee=assignee.email if assignee else None,
        events=context["events"],
        metrics=context["metrics"],
        logs=context["logs"],
        logs_count=context["logs_count"],
        report=context["report"],
        runbook=context["runbook"],
    )
    return {"filename": f"incident-{incident.id}.md", "markdown": markdown}


@router.put("/incidents/{incident_id}/steps")
def check_step(
    incident_id: int,
    payload: StepUpdate,
    current_user: User = Depends(require_editor),
    db: Session = Depends(get_db),
):
    # Locked, so that two people checking off steps at once do not undo each other.
    incident = (
        db.query(Incident)
        .filter(Incident.id == incident_id, tenant_clause(Incident, current_user))
        .with_for_update()
        .populate_existing()
        .first()
    )
    if incident is None:
        raise HTTPException(status_code=404, detail="Incident not found")
    service = db.get(Service, incident.service_id) if incident.service_id is not None else None
    if service is None or payload.step not in steps_of(service.runbook):
        raise HTTPException(status_code=404, detail="This step is no longer in the runbook")
    done = list(incident.done_steps or [])
    if payload.done != (payload.step in done):
        incident.done_steps = [*done, payload.step] if payload.done else [step for step in done if step != payload.step]
        verb = "Done" if payload.done else "Not done after all"
        add_event(db, incident, "step", f"{verb}: {payload.step}"[:2000], actor=current_user.email)
        db.commit()
    return {"done_steps": incident.done_steps or []}
