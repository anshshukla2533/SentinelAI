"""One summary message per day for each channel that asks for it."""

from datetime import datetime, timedelta

from sqlalchemy import func, update
from sqlalchemy.orm import Session

from .core import config
from .core.time import as_utc, utcnow
from .database import SessionLocal
from .models import AnalysisReport, Incident, Machine, NotificationChannel, Organization
from .notifications import SEVERITY_RANK, enqueue_digest

DAY = timedelta(days=1)
LISTED_INCIDENTS = 5


def build_digest(db: Session, organization_id: str, now: datetime) -> str:
    since = now - DAY
    incidents = db.query(Incident).filter(Incident.organization_id == organization_id)
    opened = incidents.filter(Incident.created_at >= since).count()
    resolved = incidents.filter(Incident.resolved_at >= since).count()
    active = incidents.filter(Incident.status != "resolved").all()
    active.sort(key=lambda item: (-SEVERITY_RANK.get(item.severity, 1), item.id))
    offline = (
        db.query(func.count(Machine.id))
        .filter(
            Machine.organization_id == organization_id,
            Machine.status == "active",
            Machine.offline_since.is_not(None),
        )
        .scalar()
    )
    riskiest = (
        db.query(AnalysisReport)
        .filter(
            AnalysisReport.organization_id == organization_id,
            AnalysisReport.last_evaluated_at >= since,
            AnalysisReport.risk_level != "healthy",
        )
        .order_by(AnalysisReport.risk_score.desc(), AnalysisReport.id.desc())
        .first()
    )

    lines = [f"Last 24 hours: {opened} incident{'' if opened == 1 else 's'} opened, {resolved} resolved, {len(active)} still active."]
    lines += [f"- {item.title} ({item.severity})" for item in active[:LISTED_INCIDENTS]]
    if len(active) > LISTED_INCIDENTS:
        lines.append(f"- and {len(active) - LISTED_INCIDENTS} more")
    if riskiest:
        lines.append(f"Highest risk: {riskiest.service_name} at {riskiest.risk_score}/100.")
    lines.append(f"Machines not reporting: {offline}.")
    return "\n".join(lines)


def queue_daily_digests() -> int:
    """Safe to run in several workers: only the one that moves last_digest_at sends."""
    if not config.NOTIFICATIONS_ENABLED:
        return 0
    db = SessionLocal()
    queued = 0
    try:
        now = utcnow()
        due = (
            NotificationChannel.enabled.is_(True),
            NotificationChannel.daily_digest.is_(True),
            NotificationChannel.last_digest_at <= now - DAY,
        )
        for channel in db.query(NotificationChannel).filter(*due).all():
            # Keep the same time of day, unless summaries were missed while the server was down.
            planned = as_utc(channel.last_digest_at) + DAY
            sent_at = planned if now - planned < DAY else now
            claimed = db.execute(
                update(NotificationChannel)
                .where(NotificationChannel.id == channel.id, *due)
                .values(last_digest_at=sent_at)
                .execution_options(synchronize_session=False)
            ).rowcount
            if claimed:
                name = db.get(Organization, channel.organization_id).name
                enqueue_digest(db, channel, f"Daily summary: {name}", build_digest(db, channel.organization_id, now))
                queued += 1
            db.commit()
        return queued
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
