"""Routes for a service's uptime check and runbook, and for the public status page."""

import secrets
import threading
import time
from datetime import timedelta
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import delete, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .audit import record
from .auth import get_current_user, get_db, require_admin, require_editor
from .core.time import as_utc, utcnow
from .dependencies import needed_by, needs
from .incidents import ACTIVE_STATUSES, auto_resolve, in_maintenance, worst_status
from .models import (
    Incident,
    IncidentEvent,
    Machine,
    Organization,
    Service,
    ServiceDependency,
    StatusPage,
    UptimeCheck,
    UptimeResult,
    User,
)
from .offline import connection_status
from .schemas.service import (
    AdaptiveUpdate,
    DependenciesUpdate,
    RunbookUpdate,
    StatusPageUpdate,
    TagsUpdate,
    UptimeCheckUpdate,
)
from .tenancy import get_service_or_404, machine_for_org
from .uptime import results_since, set_service_status, summarize, uptime_percent

router = APIRouter()

MAX_CHECKS = 50
PUBLIC_CACHE_SECONDS = 15
PUBLIC_HISTORY = timedelta(days=7)
# Risk scores and certificate reminders are for the team, not for visitors.
PUBLIC_SOURCES = ("health", "uptime")

_public_lock = threading.Lock()
_public_pages: dict[str, tuple[float, dict]] = {}


# --- Uptime checks ---


def _check_for(db: Session, service: Service) -> UptimeCheck | None:
    return db.query(UptimeCheck).filter(UptimeCheck.service_id == service.id).first()


@router.get("/services/{service_id}/uptime")
def get_uptime(service_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    check = _check_for(db, get_service_or_404(db, service_id, user))
    return {"check": summarize(db, check) if check else None}


@router.put("/services/{service_id}/uptime")
def set_uptime_check(
    service_id: int,
    payload: UptimeCheckUpdate,
    user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    service = get_service_or_404(db, service_id, user)
    check = _check_for(db, service)
    if check is None:
        if db.query(UptimeCheck).filter(UptimeCheck.organization_id == user.workspace_id).count() >= MAX_CHECKS:
            raise HTTPException(status_code=409, detail=f"A workspace can have at most {MAX_CHECKS} uptime checks")
        check = UptimeCheck(organization_id=user.workspace_id, service_id=service.id, created_by_user_id=user.id)
        db.add(check)
    elif check.url != payload.url:
        # Results of another address say nothing about this one.
        db.execute(delete(UptimeResult).where(UptimeResult.check_id == check.id))
    if check.url != payload.url:
        check.url = payload.url
        check.failures = 0
        check.last_checked_at = None
        check.tls_expires_at = None
        record(db, user, f"Set the uptime check of {service.name}")
    db.commit()
    return {"check": summarize(db, check)}


@router.delete("/services/{service_id}/uptime", status_code=204)
def delete_uptime_check(service_id: int, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    service = get_service_or_404(db, service_id, user)
    check = _check_for(db, service)
    if check is None:
        raise HTTPException(status_code=404, detail="This service has no uptime check")
    closed = []
    for source in ("uptime", "certificate"):
        closed += auto_resolve(
            db,
            machine_id=service.machine_id,
            service_id=service.id,
            source=source,
            message="The uptime check was removed.",
        )
    if closed:
        set_service_status(db, service, worst_status(db, service, "healthy"))
    db.execute(delete(UptimeResult).where(UptimeResult.check_id == check.id))
    db.delete(check)
    record(db, user, f"Removed the uptime check of {service.name}")
    db.commit()


# --- Tags, dependencies, and adaptive limits ---


def _change_settings(db: Session, service: Service, **values) -> None:
    """The last-seen column changes on every write, but a settings change is not a sign of life."""
    db.execute(update(Service).where(Service.id == service.id).values(**values, last_seen_at=Service.last_seen_at))


@router.put("/services/{service_id}/tags")
def set_tags(
    service_id: int, payload: TagsUpdate, user: User = Depends(require_editor), db: Session = Depends(get_db)
):
    service = get_service_or_404(db, service_id, user)
    if payload.tags != (service.tags or []):
        _change_settings(db, service, tags=payload.tags)
        record(db, user, f"Changed the tags of {service.name}: {', '.join(payload.tags) or 'none'}")
        db.commit()
    return {"tags": payload.tags}


@router.get("/services/{service_id}/dependencies")
def get_dependencies(service_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    service = get_service_or_404(db, service_id, user)
    return {
        "needs": needs(db, user.workspace_id, {service.id}),
        "needed_by": needed_by(db, user.workspace_id, {service.id}),
    }


@router.put("/services/{service_id}/dependencies")
def set_dependencies(
    service_id: int,
    payload: DependenciesUpdate,
    user: User = Depends(require_editor),
    db: Session = Depends(get_db),
):
    service = get_service_or_404(db, service_id, user)
    wanted = set(payload.service_ids)
    if service.id in wanted:
        raise HTTPException(status_code=409, detail="A service cannot depend on itself")
    known = db.query(Service.id).filter(Service.organization_id == user.workspace_id, Service.id.in_(wanted)).count()
    if known != len(wanted):
        raise HTTPException(status_code=404, detail="Service not found")
    db.execute(delete(ServiceDependency).where(ServiceDependency.service_id == service.id))
    db.add_all(
        ServiceDependency(organization_id=user.workspace_id, service_id=service.id, depends_on_id=item)
        for item in sorted(wanted)
    )
    record(db, user, f"Changed what {service.name} depends on")
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Someone else changed this at the same time. Try again.")
    return get_dependencies(service_id, user, db)


@router.put("/services/{service_id}/adaptive")
def set_adaptive(
    service_id: int, payload: AdaptiveUpdate, user: User = Depends(require_admin), db: Session = Depends(get_db)
):
    service = get_service_or_404(db, service_id, user)
    if payload.enabled != service.adaptive:
        _change_settings(db, service, adaptive=payload.enabled)
        record(db, user, f"Turned {'on' if payload.enabled else 'off'} adaptive limits for {service.name}")
        db.commit()
    return {"enabled": payload.enabled}


# --- Runbooks ---


@router.put("/services/{service_id}/runbook")
def save_runbook(
    service_id: int,
    payload: RunbookUpdate,
    user: User = Depends(require_editor),
    db: Session = Depends(get_db),
):
    service = get_service_or_404(db, service_id, user)
    text = payload.cleaned()
    if text != service.runbook:
        db.execute(
            update(Service).where(Service.id == service.id).values(runbook=text, last_seen_at=Service.last_seen_at)
        )
        record(db, user, f"{'Changed' if text else 'Removed'} the runbook of {service.name}")
        db.commit()
    return {"runbook": text}


@router.get("/machines/{machine_id}/runbook")
def get_machine_runbook(machine_id: UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return {"runbook": machine_for_org(db, user, machine_id).runbook}


@router.put("/machines/{machine_id}/runbook")
def save_machine_runbook(
    machine_id: UUID,
    payload: RunbookUpdate,
    user: User = Depends(require_editor),
    db: Session = Depends(get_db),
):
    machine = machine_for_org(db, user, machine_id)
    text = payload.cleaned()
    if text != machine.runbook:
        machine.runbook = text
        record(db, user, f"{'Changed' if text else 'Removed'} the runbook of {machine.name}")
        db.commit()
    return {"runbook": text}


# --- Status page ---


def _default_title(workspace_name: str) -> str:
    """New workspaces are named after their owner's email address, which must not end up in public."""
    return "Service status" if "@" in workspace_name else workspace_name


def _serialize_page(db: Session, user: User, page: StatusPage | None) -> dict:
    services = (
        db.query(Service)
        .filter(Service.organization_id == user.workspace_id, Service.public_name.is_not(None))
        .order_by(Service.public_name)
    )
    return {
        "title": page.title if page else _default_title(db.get(Organization, user.workspace_id).name),
        "slug": page.slug if page else None,
        "enabled": bool(page and page.enabled),
        "expires_at": as_utc(page.expires_at) if page else None,
        "expired": bool(page and page.expires_at and as_utc(page.expires_at) <= utcnow()),
        "services": [{"id": item.id, "name": item.public_name} for item in services],
    }


@router.get("/status-page")
def get_status_page(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    page = db.query(StatusPage).filter(StatusPage.organization_id == user.workspace_id).first()
    return _serialize_page(db, user, page)


@router.put("/status-page")
def save_status_page(
    payload: StatusPageUpdate,
    user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    chosen = {item.id: item.name for item in payload.services}
    services = db.query(Service).filter(Service.organization_id == user.workspace_id).all()
    if chosen.keys() - {item.id for item in services}:
        raise HTTPException(status_code=404, detail="Service not found")
    if payload.enabled and not chosen:
        raise HTTPException(status_code=409, detail="Choose at least one service to show")

    if payload.enabled and payload.expires_at and payload.expires_at <= utcnow():
        raise HTTPException(status_code=409, detail="Choose an end date in the future, or leave it empty")

    page = db.query(StatusPage).filter(StatusPage.organization_id == user.workspace_id).first()
    if page is None:
        page = StatusPage(organization_id=user.workspace_id)
        db.add(page)
    page.title = payload.title
    page.slug = payload.slug or secrets.token_hex(12)
    page.enabled = payload.enabled
    page.expires_at = as_utc(payload.expires_at)
    for service in services:
        if service.public_name != chosen.get(service.id):
            db.execute(
                update(Service)
                .where(Service.id == service.id)
                .values(public_name=chosen.get(service.id), last_seen_at=Service.last_seen_at)
            )
    record(db, user, f"{'Published' if payload.enabled else 'Turned off'} the status page")
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="This address is taken. Choose another one.")
    with _public_lock:
        _public_pages.clear()
    db.refresh(page)
    return _serialize_page(db, user, page)


def _public_status(db: Session, service: Service, severities: set[str], checked: bool) -> str:
    if in_maintenance(db, service.machine_id, service.name):
        return "maintenance"
    if "critical" in severities:
        return "outage"
    if severities:
        return "degraded"
    # Without an agent or an uptime check nobody knows, so do not claim that it works.
    if not checked and connection_status(db.get(Machine, service.machine_id)) in {"offline", "revoked", "never_connected"}:
        return "unknown"
    return "operational"


def _build_public_page(db: Session, page: StatusPage) -> dict:
    now = utcnow()
    services = (
        db.query(Service)
        .filter(Service.organization_id == page.organization_id, Service.public_name.is_not(None))
        .order_by(Service.public_name)
        .all()
    )
    names = {service.id: service.public_name for service in services}
    recent = (
        db.query(Incident)
        .filter(
            Incident.service_id.in_(names),
            Incident.source.in_(PUBLIC_SOURCES),
            Incident.status.in_(ACTIVE_STATUSES) | (Incident.created_at >= now - PUBLIC_HISTORY),
        )
        .order_by(Incident.id.desc())
        .limit(50)
        .all()
    )
    updates: dict[int, list] = {}
    for event in (
        db.query(IncidentEvent)
        .filter(IncidentEvent.incident_id.in_([item.id for item in recent]), IncidentEvent.public.is_(True))
        .order_by(IncidentEvent.id)
    ):
        updates.setdefault(event.incident_id, []).append({"time": as_utc(event.created_at), "message": event.message})

    shown = []
    for service in services:
        check = _check_for(db, service)
        active = {item.severity for item in recent if item.service_id == service.id and item.status in ACTIVE_STATUSES}
        results = results_since(db, check.id, PUBLIC_HISTORY) if check else []
        shown.append(
            {
                "name": service.public_name,
                "status": _public_status(db, service, active, bool(results)),
                "uptime_7d": uptime_percent(results),
            }
        )
    return {
        "title": page.title,
        "updated_at": now,
        "services": shown,
        # Incident titles and internal notes can name hosts or processes, so they stay private.
        "incidents": [
            {
                "service": names[item.service_id],
                "status": "outage" if item.severity == "critical" else "degraded",
                "started_at": as_utc(item.created_at),
                "resolved_at": as_utc(item.resolved_at),
                "updates": updates.get(item.id, []),
            }
            for item in recent
        ],
    }


@router.get("/public/status/{slug}")
def read_public_status(slug: str, response: Response, db: Session = Depends(get_db)):
    """The only route that answers without signing in. It shows only what an admin chose to publish."""
    response.headers["Cache-Control"] = f"public, max-age={PUBLIC_CACHE_SECONDS}"
    with _public_lock:
        cached = _public_pages.get(slug)
    if cached and time.monotonic() - cached[0] < PUBLIC_CACHE_SECONDS:
        return cached[1]
    page = (
        db.query(StatusPage)
        .filter(
            StatusPage.slug == slug,
            StatusPage.enabled.is_(True),
            StatusPage.expires_at.is_(None) | (StatusPage.expires_at > utcnow()),
        )
        .first()
    )
    if page is None:
        raise HTTPException(status_code=404, detail="Status page not found")
    result = _build_public_page(db, page)
    with _public_lock:
        _public_pages[slug] = (time.monotonic(), result)
    return result
