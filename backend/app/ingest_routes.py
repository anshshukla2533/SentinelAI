"""Routes that agents write to: metrics, service health, logs, and risk checks."""

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy.orm import Session

from .analysis import analysis_response, build_analysis_report, calculate_service_status, save_report
from .auth import get_agent_machine, get_agent_user
from .database import SessionLocal
from .incidents import auto_resolve, raise_incident, worst_status
from .models import Incident, LogEntry, Machine, Metric, User
from .notifications import deliver_pending
from .schemas import AnalysisRequest, LogEntryCreate, MetricCreate, ServiceHealthCreate
from .schemas.log import LOG_LEVELS
from .services import get_service_by_identity, upsert_service_for_write
from .thresholds import thresholds_for

router = APIRouter()


@router.post("/metrics")
def create_metric(
    metric: MetricCreate,
    agent_user: User = Depends(get_agent_user),
    agent_machine: Machine = Depends(get_agent_machine),
):
    db: Session = SessionLocal()
    try:
        new_metric = Metric(
            user_id=agent_user.id,
            organization_id=agent_machine.organization_id,
            machine_id=agent_machine.id,
            service_name=metric.service_name,
            cpu=metric.cpu,
            memory=metric.memory,
            disk=metric.disk,
            network_sent=metric.network_sent,
            network_recv=metric.network_recv,
            load_average=metric.load_average,
            uptime=metric.uptime,
            hostname=metric.hostname,
            operating_system=metric.operating_system,
        )

        db.add(new_metric)
        upsert_service_for_write(
            db,
            agent_user,
            metric.service_name,
            metric.hostname,
            machine=agent_machine,
        )
        db.commit()
        db.refresh(new_metric)

        return {"message": "Metric stored successfully", "id": new_metric.id}
    finally:
        db.close()


@router.post("/services/health")
def report_service_health(
    health: ServiceHealthCreate,
    background_tasks: BackgroundTasks,
    agent_user: User = Depends(get_agent_user),
    agent_machine: Machine = Depends(get_agent_machine),
):
    db: Session = SessionLocal()
    try:
        limits = thresholds_for(get_service_by_identity(db, agent_user, health.service_name, agent_machine))
        status_value = calculate_service_status(health, limits)
        service = upsert_service_for_write(
            db,
            agent_user,
            health.service_name,
            health.hostname,
            status=status_value,
            process_name=health.process_name,
            machine=agent_machine,
        )

        db.flush()
        incident = None
        resolved_incidents = []
        if status_value == "healthy":
            resolved_incidents = auto_resolve(
                db,
                machine_id=agent_machine.id,
                service_id=service.id,
                source="health",
                message="Service is healthy again.",
            )
        else:
            incident = raise_incident(
                db,
                user_id=agent_user.id,
                organization_id=agent_machine.organization_id,
                machine_id=agent_machine.id,
                service_id=service.id,
                service_name=service.name,
                source="health",
                severity=status_value,
                title=f"{service.name} is {'using too many resources' if health.running else 'not running'}",
                message=(
                    f"Process CPU {health.process_cpu or 0}% (limit {limits.cpu_limit}%), "
                    f"memory {health.process_memory or 0}% (limit {limits.memory_limit}%)."
                    if health.running
                    else "The agent could not find it running."
                ),
            )
        service.status = worst_status(db, service, status_value)
        db.commit()
        db.refresh(service)

        response = {
            "message": "Service health stored successfully",
            "service_id": service.id,
            "status": service.status,
        }
        background_tasks.add_task(deliver_pending)

        if incident:
            response["incident_id"] = incident.id
        if resolved_incidents:
            response["resolved_incident_ids"] = [item.id for item in resolved_incidents]

        return response
    finally:
        db.close()


@router.post("/logs")
def create_log(
    log_entry: LogEntryCreate,
    agent_user: User = Depends(get_agent_user),
    agent_machine: Machine = Depends(get_agent_machine),
):
    level = log_entry.level.lower()

    if level not in LOG_LEVELS:
        raise HTTPException(
            status_code=400,
            detail=f"Level must be one of: {', '.join(sorted(LOG_LEVELS))}",
        )

    db: Session = SessionLocal()
    try:
        new_log = LogEntry(
            user_id=agent_user.id,
            organization_id=agent_machine.organization_id,
            machine_id=agent_machine.id,
            service_name=log_entry.service_name,
            hostname=log_entry.hostname,
            level=level,
            message=log_entry.message,
            source=log_entry.source,
        )

        db.add(new_log)
        db.commit()
        db.refresh(new_log)

        return {"message": "Log stored successfully", "id": new_log.id}
    finally:
        db.close()


@router.post("/analysis/run")
def run_analysis(
    request: AnalysisRequest,
    background_tasks: BackgroundTasks,
    agent_user: User = Depends(get_agent_user),
    agent_machine: Machine = Depends(get_agent_machine),
):
    bounded_window = min(max(request.window_minutes, 1), 1440)
    window_start = datetime.now(timezone.utc) - timedelta(minutes=bounded_window)
    db: Session = SessionLocal()

    try:
        metrics_query = db.query(Metric).filter(
            Metric.organization_id == agent_machine.organization_id,
            Metric.service_name == request.service_name,
            Metric.created_at >= window_start,
            Metric.machine_id == agent_machine.id,
        )
        logs_query = db.query(LogEntry).filter(
            LogEntry.organization_id == agent_machine.organization_id,
            LogEntry.service_name == request.service_name,
            LogEntry.created_at >= window_start,
            LogEntry.machine_id == agent_machine.id,
        )

        if request.hostname:
            metrics_query = metrics_query.filter(Metric.hostname == request.hostname)
            logs_query = logs_query.filter(LogEntry.hostname == request.hostname)

        metrics = metrics_query.order_by(Metric.created_at.asc()).all()
        logs = logs_query.order_by(LogEntry.created_at.desc()).all()
        open_incidents = (
            db.query(Incident)
            .filter(
                Incident.organization_id == agent_machine.organization_id,
                Incident.service_name == request.service_name,
                Incident.machine_id == agent_machine.id,
                Incident.status.in_(["open", "investigating"]),
                # Counting its own incident would keep the score high after the cause is gone.
                Incident.source != "analysis",
            )
            .all()
        )

        service = get_service_by_identity(db, agent_user, request.service_name, agent_machine)
        analysis = build_analysis_report(
            request.service_name,
            request.hostname,
            metrics,
            logs,
            open_incidents,
            thresholds_for(service),
        )
        report = save_report(db, agent_user.id, agent_machine, analysis, request.notification_target)

        incident = None
        if analysis["risk_level"] == "healthy":
            if service is not None:
                auto_resolve(
                    db,
                    machine_id=agent_machine.id,
                    service_id=service.id,
                    source="analysis",
                    message=f"Risk score is back to {analysis['risk_score']}/100.",
                )
                service.status = worst_status(db, service, "healthy")
        else:
            service = upsert_service_for_write(
                db,
                agent_user,
                request.service_name,
                request.hostname,
                machine=agent_machine,
            )
            db.flush()
            incident = raise_incident(
                db,
                user_id=agent_user.id,
                organization_id=agent_machine.organization_id,
                machine_id=agent_machine.id,
                service_id=service.id,
                service_name=service.name,
                source="analysis",
                severity=analysis["risk_level"],
                title=f"{service.name} risk is {analysis['risk_level']}",
                message=analysis["summary"][:2000],
                email_target=request.notification_target,
                report_id=report.id,
            )
            service.status = worst_status(db, service, analysis["risk_level"])

        db.commit()
        background_tasks.add_task(deliver_pending)
        return analysis_response(report, incident, len(metrics), len(logs))
    finally:
        db.close()
