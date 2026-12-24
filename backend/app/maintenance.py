"""Delete old telemetry and report rows.

Run daily or on a schedule:
    cd backend && .venv/Scripts/python.exe -m app.maintenance
    cd backend && .venv/Scripts/python.exe -m app.maintenance --dry-run

Check for offline machines and send pending notifications (only needed on a schedule
when SENTINEL_BACKGROUND_CHECKS=false):
    cd backend && .venv/Scripts/python.exe -m app.maintenance --check-offline
"""

import argparse
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, select

from .core import config
from .database import SessionLocal
from .models import (
    AnalysisReport,
    AuditEvent,
    Incident,
    IncidentEvent,
    LogEntry,
    Metric,
    NotificationEvent,
    UptimeResult,
)

BATCH_SIZE = 5000

RETENTION_TABLES = (
    ("metrics", Metric, "METRICS_RETENTION_DAYS", None),
    ("logs", LogEntry, "LOGS_RETENTION_DAYS", None),
    ("reports", AnalysisReport, "REPORTS_RETENTION_DAYS", None),
    ("incidents", Incident, "INCIDENTS_RETENTION_DAYS", {"status": "resolved"}),
    ("notifications", NotificationEvent, "NOTIFICATIONS_RETENTION_DAYS", None),
    ("audit", AuditEvent, "AUDIT_RETENTION_DAYS", None),
    ("uptime", UptimeResult, "UPTIME_RETENTION_DAYS", None),
)


def _delete_old_rows(db, model, cutoff, extra_filters=None, batch_size=BATCH_SIZE, dry_run=False):
    conditions = [model.created_at < cutoff]
    if extra_filters:
        conditions.extend(getattr(model, key) == value for key, value in extra_filters.items())

    if dry_run:
        return db.query(model.id).filter(*conditions).count()

    deleted = 0
    while True:
        ids = [
            row[0]
            for row in db.execute(
                select(model.id).where(*conditions).limit(batch_size)
            ).all()
        ]
        if not ids:
            break
        if model is Incident:
            db.execute(delete(IncidentEvent).where(IncidentEvent.incident_id.in_(ids)))
        db.execute(delete(model).where(model.id.in_(ids)))
        db.commit()
        deleted += len(ids)
    return deleted


def run_cleanup(dry_run=False, now=None, batch_size=BATCH_SIZE):
    """Delete rows older than each retention cutoff. Return deleted counts by table."""
    current_time = now or datetime.now(timezone.utc)
    db = SessionLocal()
    results = {}
    try:
        for name, model, config_name, extra_filters in RETENTION_TABLES:
            days = getattr(config, config_name, 0)
            if days <= 0:
                results[name] = 0
                print(f"{name}: skipped ({config_name}={days})")
                continue

            cutoff = current_time - timedelta(days=days)
            count = _delete_old_rows(
                db,
                model,
                cutoff,
                extra_filters=extra_filters,
                batch_size=batch_size,
                dry_run=dry_run,
            )
            results[name] = count
            action = "would delete" if dry_run else "deleted"
            print(f"{name}: {action} {count} row(s) older than {cutoff.isoformat()}")
        return results
    finally:
        db.close()


def main(argv=None):
    parser = argparse.ArgumentParser(description="Delete old SentinelAI data.")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show how many rows would be deleted, but do not delete them.",
    )
    parser.add_argument(
        "--check-offline",
        action="store_true",
        help="Check uptime addresses, open incidents for machines that stopped reporting, then send daily summaries and pending notifications.",
    )
    args = parser.parse_args(argv)
    if args.check_offline:
        from .digest import queue_daily_digests
        from .notifications import deliver_pending
        from .offline import check_offline_machines
        from .uptime import run_uptime_checks

        print(f"Addresses checked: {run_uptime_checks()}")
        print(f"Offline machines found: {check_offline_machines()}")
        print(f"Daily summaries queued: {queue_daily_digests()}")
        print(f"Notifications sent: {deliver_pending()}")
        return 0

    results = run_cleanup(dry_run=args.dry_run)
    prefix = "Dry run:" if args.dry_run else "Cleanup complete:"
    print(prefix, ", ".join(f"{name}={count}" for name, count in results.items()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
