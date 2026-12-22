"""Detect machines that stopped reporting, and their recovery."""

import logging
import threading
from datetime import timedelta

from sqlalchemy import update
from sqlalchemy.orm import Session

from .core import config
from .core.time import as_utc, utcnow
from .database import SessionLocal
from .digest import queue_daily_digests
from .incidents import auto_resolve, in_maintenance, raise_incident
from .models import Machine
from .notifications import deliver_pending

logger = logging.getLogger("sentinel.offline")


def connection_status(machine: Machine) -> str:
    """Return revoked, never_connected, online, stale, or offline."""
    if machine.status == "revoked":
        return "revoked"
    last_seen = as_utc(machine.last_seen_at)
    if last_seen is None or machine.status == "pending":
        return "never_connected"
    age = (utcnow() - last_seen).total_seconds()
    if machine.offline_since is not None or age > config.OFFLINE_AFTER_SECONDS:
        return "offline"
    return "stale" if age > config.OFFLINE_AFTER_SECONDS / 2 else "online"


def check_offline_machines() -> int:
    """Open one incident per machine that passed the grace period. Safe to run concurrently."""
    db = SessionLocal()
    found = 0
    try:
        cutoff = utcnow() - timedelta(seconds=config.OFFLINE_AFTER_SECONDS)
        overdue = (
            Machine.status == "active",
            Machine.offline_since.is_(None),
            Machine.last_seen_at < cutoff,
        )
        for machine in db.query(Machine).filter(*overdue).all():
            if in_maintenance(db, machine.id):
                continue
            # Only the worker that flips offline_since opens the incident.
            claimed = db.execute(
                update(Machine)
                .where(Machine.id == machine.id, *overdue)
                .values(offline_since=utcnow())
                .execution_options(synchronize_session=False)
            ).rowcount
            if claimed:
                last_seen = as_utc(machine.last_seen_at).strftime("%Y-%m-%d %H:%M:%S UTC")
                raise_incident(
                    db,
                    user_id=machine.created_by_user_id,
                    organization_id=machine.organization_id,
                    machine_id=machine.id,
                    service_id=None,
                    service_name=machine.name,
                    source="offline",
                    severity="critical",
                    title=f"{machine.name} stopped reporting",
                    message=f"No telemetry since {last_seen}.",
                )
                found += 1
            db.commit()
        return found
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def mark_recovered(db: Session, machine: Machine, message: str = "Telemetry resumed.") -> bool:
    """Close the offline incident. The caller commits."""
    if machine.offline_since is None:
        return False
    machine.offline_since = None
    auto_resolve(db, machine_id=machine.id, service_id=None, source="offline", message=message)
    return True


def run_background_checks(stop: threading.Event, *tasks) -> None:
    while not stop.wait(config.BACKGROUND_INTERVAL_SECONDS):
        for task in tasks or (check_offline_machines, queue_daily_digests, deliver_pending):
            try:
                task()
            except Exception:
                logger.exception("Background check failed: %s", task.__name__)
