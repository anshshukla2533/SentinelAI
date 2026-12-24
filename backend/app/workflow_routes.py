"""Routes for metric history, search, incident notes, maintenance windows, and notification channels."""

from typing import Literal
from urllib.parse import urlsplit
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import or_
from sqlalchemy.orm import Session

from .audit import record
from .auth import get_current_user, get_db, require_admin, require_editor
from .core.time import utcnow
from .history import machine_activity, metric_history
from .incidents import add_event
from .models import (
    Incident,
    LogEntry,
    Machine,
    MaintenanceWindow,
    Metric,
    NotificationChannel,
    NotificationEvent,
    User,
)
from .notifications import deliver_pending, enqueue_test
from .schemas.workflow import ChannelCreate, ChannelUpdate, IncidentNoteCreate, MaintenanceWindowCreate

router = APIRouter()


def _workspace_machine(db: Session, user: User, machine_id: UUID) -> Machine:
    machine = db.query(Machine).filter(Machine.id == machine_id, Machine.organization_id == user.workspace_id).first()
    if machine is None:
        raise HTTPException(status_code=404, detail="Machine not found")
    return machine


def like_pattern(term: str) -> str:
    escaped = term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


# --- Metrics and search ---


@router.get("/metrics/history")
def get_metric_history(
    range_name: Literal["15m", "1h", "6h", "24h", "7d"] = Query("1h", alias="range"),
    machine_id: UUID | None = None,
    service_name: str | None = Query(None, max_length=120),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    filters = [Metric.organization_id == user.workspace_id]
    if machine_id is not None:
        filters.append(Metric.machine_id == _workspace_machine(db, user, machine_id).id)
    if service_name:
        filters.append(Metric.service_name == service_name)
    return metric_history(db, filters, range_name)


@router.get("/machines/activity")
def get_machine_activity(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return machine_activity(db, [Metric.organization_id == user.workspace_id])


@router.get("/search")
def search_workspace(
    q: str = Query(min_length=2, max_length=100),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    pattern = like_pattern(q.strip())

    def matches(*columns):
        return or_(*(column.ilike(pattern, escape="\\") for column in columns))

    machines = (
        db.query(Machine)
        .filter(Machine.organization_id == user.workspace_id, matches(Machine.name, Machine.hostname))
        .order_by(Machine.name)
        .limit(5)
    )
    incidents = (
        db.query(Incident)
        .filter(Incident.organization_id == user.workspace_id, matches(Incident.title, Incident.service_name))
        .order_by(Incident.id.desc())
        .limit(5)
    )
    logs = (
        db.query(LogEntry)
        .filter(LogEntry.organization_id == user.workspace_id, matches(LogEntry.message, LogEntry.service_name))
        .order_by(LogEntry.id.desc())
        .limit(5)
    )
    return {
        "machines": [{"id": item.id, "name": item.name, "hostname": item.hostname} for item in machines],
        "incidents": [
            {"id": item.id, "title": item.title, "severity": item.severity, "status": item.status}
            for item in incidents
        ],
        "logs": [{"id": item.id, "message": item.message, "service_name": item.service_name} for item in logs],
    }


# --- Incident notes ---


@router.post("/incidents/{incident_id}/notes", status_code=201)
def add_incident_note(
    incident_id: int,
    payload: IncidentNoteCreate,
    user: User = Depends(require_editor),
    db: Session = Depends(get_db),
):
    incident = db.query(Incident).filter(Incident.id == incident_id, Incident.organization_id == user.workspace_id).first()
    if incident is None:
        raise HTTPException(status_code=404, detail="Incident not found")
    event = add_event(db, incident, "note", payload.message, actor=user.email)
    event.public = payload.public
    db.commit()
    return event


# --- Maintenance windows ---


@router.get("/maintenance-windows")
def list_maintenance_windows(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Current and upcoming windows."""
    return (
        db.query(MaintenanceWindow)
        .filter(MaintenanceWindow.organization_id == user.workspace_id, MaintenanceWindow.ends_at > utcnow())
        .order_by(MaintenanceWindow.starts_at)
        .limit(200)
        .all()
    )


@router.post("/maintenance-windows", status_code=201)
def create_maintenance_window(
    payload: MaintenanceWindowCreate,
    user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    machine = _workspace_machine(db, user, payload.machine_id)
    window = MaintenanceWindow(
        organization_id=machine.organization_id,
        created_by_user_id=user.id,
        **payload.model_dump(),
    )
    db.add(window)
    record(db, user, f"Scheduled maintenance on {machine.name}: {payload.reason}")
    db.commit()
    db.refresh(window)
    return window


@router.delete("/maintenance-windows/{window_id}", status_code=204)
def end_maintenance_window(
    window_id: int,
    user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    window = (
        db.query(MaintenanceWindow)
        .filter(MaintenanceWindow.id == window_id, MaintenanceWindow.organization_id == user.workspace_id)
        .first()
    )
    if window is None:
        raise HTTPException(status_code=404, detail="Maintenance window not found")
    record(db, user, f"Ended maintenance: {window.reason}")
    db.delete(window)
    db.commit()


# --- Notification channels ---


def _mask(channel: NotificationChannel) -> str:
    if channel.type == "email":
        return channel.destination
    return f"{urlsplit(channel.destination).hostname}/…"


def _serialize_channel(db: Session, channel: NotificationChannel) -> dict:
    last = (
        db.query(NotificationEvent)
        .filter(NotificationEvent.channel_id == channel.id)
        .order_by(NotificationEvent.id.desc())
        .first()
    )
    return {
        "id": channel.id,
        "type": channel.type,
        "name": channel.name,
        "destination": _mask(channel),
        "enabled": channel.enabled,
        "min_severity": channel.min_severity,
        "events": channel.events.split(","),
        "daily_digest": channel.daily_digest,
        "last_delivery": _serialize_delivery(last) if last else None,
    }


def _serialize_delivery(event: NotificationEvent) -> dict:
    return {
        "id": event.id,
        "channel_id": event.channel_id,
        "incident_id": event.incident_id,
        "event_type": event.event_type,
        "state": event.state,
        "attempts": event.attempts,
        "error": event.error,
        "created_at": event.created_at,
        "sent_at": event.sent_at,
    }


def _workspace_channel(db: Session, user: User, channel_id: int) -> NotificationChannel:
    channel = (
        db.query(NotificationChannel)
        .filter(NotificationChannel.id == channel_id, NotificationChannel.organization_id == user.workspace_id)
        .first()
    )
    if channel is None:
        raise HTTPException(status_code=404, detail="Channel not found")
    return channel


@router.get("/notification-channels")
def list_channels(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    channels = (
        db.query(NotificationChannel)
        .filter(NotificationChannel.organization_id == user.workspace_id)
        .order_by(NotificationChannel.id)
        .all()
    )
    return [_serialize_channel(db, channel) for channel in channels]


@router.post("/notification-channels", status_code=201)
def create_channel(
    payload: ChannelCreate,
    user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    if db.query(NotificationChannel).filter(NotificationChannel.organization_id == user.workspace_id).count() >= 20:
        raise HTTPException(status_code=409, detail="A workspace can have at most 20 channels")
    channel = NotificationChannel(
        organization_id=user.workspace_id,
        created_by_user_id=user.id,
        type=payload.type,
        name=payload.name,
        destination=payload.destination,
        enabled=True,
        min_severity=payload.min_severity,
        events=",".join(dict.fromkeys(payload.events)),
        daily_digest=payload.daily_digest,
        # The first summary arrives one day after it is turned on.
        last_digest_at=utcnow() if payload.daily_digest else None,
    )
    db.add(channel)
    record(db, user, f"Added {channel.type} channel {channel.name}")
    db.commit()
    db.refresh(channel)
    return _serialize_channel(db, channel)


@router.patch("/notification-channels/{channel_id}")
def update_channel(
    channel_id: int,
    payload: ChannelUpdate,
    user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    channel = _workspace_channel(db, user, channel_id)
    if payload.daily_digest and not channel.daily_digest:
        channel.last_digest_at = utcnow()
    for field, value in payload.model_dump(exclude_none=True).items():
        setattr(channel, field, ",".join(dict.fromkeys(value)) if field == "events" else value)
    changed = ", ".join(name.replace("_", " ") for name in payload.model_dump(exclude_none=True))
    record(db, user, f"Changed channel {channel.name}: {changed}")
    db.commit()
    return _serialize_channel(db, channel)


@router.delete("/notification-channels/{channel_id}", status_code=204)
def delete_channel(channel_id: int, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    channel = _workspace_channel(db, user, channel_id)
    record(db, user, f"Deleted channel {channel.name}")
    db.delete(channel)
    db.commit()


@router.post("/notification-channels/{channel_id}/test")
def send_test_notification(
    channel_id: int,
    user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    channel = _workspace_channel(db, user, channel_id)
    key = enqueue_test(db, channel)
    db.commit()
    deliver_pending(key=key)
    event = (
        db.query(NotificationEvent)
        .filter(NotificationEvent.idempotency_key == key)
        .populate_existing()
        .one()
    )
    return _serialize_delivery(event)


@router.get("/notifications")
def list_deliveries(
    limit: int = Query(20, ge=1, le=100),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    events = (
        db.query(NotificationEvent)
        .filter(NotificationEvent.organization_id == user.workspace_id)
        .order_by(NotificationEvent.id.desc())
        .limit(limit)
    )
    return [_serialize_delivery(event) for event in events]
