"""Incident lifecycle: opening, escalating, and resolving, with timeline and notifications."""

from sqlalchemy import or_
from sqlalchemy.orm import Session

from .core.time import utcnow
from .models import Incident, IncidentEvent, MaintenanceWindow, Service
from .notifications import SEVERITY_RANK, enqueue_incident

ACTIVE_STATUSES = ("open", "investigating")


def add_event(db: Session, incident: Incident, kind: str, message: str, actor: str | None = None) -> IncidentEvent:
    event = IncidentEvent(incident_id=incident.id, kind=kind, message=message, actor=actor, created_at=utcnow())
    db.add(event)
    db.flush()
    return event


def in_maintenance(db: Session, machine_id, service_name: str | None = None) -> bool:
    """A window without a service covers the whole machine."""
    now = utcnow()
    scope = MaintenanceWindow.service_name.is_(None)
    if service_name is not None:
        scope = or_(scope, MaintenanceWindow.service_name == service_name)
    return (
        db.query(MaintenanceWindow.id)
        .filter(
            MaintenanceWindow.machine_id == machine_id,
            MaintenanceWindow.starts_at <= now,
            MaintenanceWindow.ends_at > now,
            scope,
        )
        .first()
        is not None
    )


def _active(db: Session, machine_id, service_id: int | None, source: str | None = None):
    query = db.query(Incident).filter(
        Incident.machine_id == machine_id,
        Incident.service_id == service_id if service_id is not None else Incident.service_id.is_(None),
        Incident.status.in_(ACTIVE_STATUSES),
    )
    if source is not None:
        query = query.filter(Incident.source == source)
    return query


def raise_incident(
    db: Session,
    *,
    user_id: int,
    organization_id: str,
    machine_id,
    service_id: int | None,
    service_name: str,
    source: str,
    severity: str,
    title: str,
    message: str,
    email_target: str | None = None,
    report_id: int | None = None,
) -> Incident | None:
    """Open an incident, or update the severity of the active one from the same source."""
    db.flush()
    incident = _active(db, machine_id, service_id, source).first()
    if incident is not None:
        if incident.severity != severity:
            escalated = SEVERITY_RANK.get(severity, 1) > SEVERITY_RANK.get(incident.severity, 1)
            incident.severity = severity
            incident.title = title
            event = add_event(db, incident, "severity", f"Severity changed to {severity}. {message}")
            if escalated:
                enqueue_incident(db, incident, event, "escalated", email_target, report_id)
        return incident

    if in_maintenance(db, machine_id, service_name if service_id is not None else None):
        return None

    incident = Incident(
        user_id=user_id,
        organization_id=organization_id,
        machine_id=machine_id,
        service_id=service_id,
        service_name=service_name,
        title=title,
        severity=severity,
        status="open",
        source=source,
    )
    db.add(incident)
    db.flush()
    event = add_event(db, incident, "opened", message)
    enqueue_incident(db, incident, event, "opened", email_target, report_id)
    return incident


def auto_resolve(db: Session, *, machine_id, service_id: int | None, source: str, message: str) -> list[Incident]:
    db.flush()
    incidents = _active(db, machine_id, service_id, source).all()
    for incident in incidents:
        incident.status = "resolved"
        incident.resolved_at = utcnow()
        event = add_event(db, incident, "resolved", message)
        enqueue_incident(db, incident, event, "resolved")
    return incidents


def worst_status(db: Session, service: Service, base: str) -> str:
    """One healthy signal must not hide an active incident from another source."""
    db.flush()
    severities = [row[0] for row in _active(db, service.machine_id, service.id).with_entities(Incident.severity)]
    rank = {"healthy": 0, "warning": 1, "critical": 2}
    return max([base, *(item for item in severities if item in rank)], key=lambda item: rank.get(item, 0))
