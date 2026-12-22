import logging
import threading
import time
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import UUID, uuid4

from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException, Query, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from sqlalchemy import and_, func, or_, text
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from .auth import (
    create_machine_api_key,
    get_db,
    get_agent_machine,
    get_agent_user,
    get_current_user,
    hash_machine_api_key,
    require_admin,
    serialize_user,
)
from .core import config
from .core.config import ALLOWED_ORIGINS, CLEANUP_ON_STARTUP, LOG_LEVEL, validate_config
from .core.time import as_utc, utcnow
from .database import Base, SessionLocal, engine
from .incidents import add_event, auto_resolve, raise_incident, worst_status
from .limits import add_security_headers, guard_requests
from .migrations import upgrade_database
from .models import (
    AnalysisReport,
    Incident,
    IncidentEvent,
    LogEntry,
    Machine,
    Metric,
    Organization,
    Service,
    User,
)
from .notifications import deliver_pending, enqueue_incident
from .offline import connection_status, mark_recovered, run_background_checks
from .schemas.log import LOG_LEVELS
from .schemas import (
    AnalysisRequest,
    MachineCreate,
    MachineCreateResponse,
    MachineRead,
    IncidentStatusUpdate,
    LogEntryCreate,
    MetricCreate,
    ServiceHealthCreate,
    ServiceLimitsUpdate,
    UserRead,
)
from .team_routes import router as team_router
from .thresholds import DEFAULTS, Thresholds, exceeds, thresholds_for
from .workflow_routes import like_pattern, router as workflow_router

validate_config()

if config.MIGRATE_ON_STARTUP:
    try:
        upgrade_database()
    except ModuleNotFoundError:
        Base.metadata.create_all(bind=engine)

logging.basicConfig(
    level=getattr(logging, LOG_LEVEL, logging.INFO),
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger("sentinel")
logger.setLevel(getattr(logging, LOG_LEVEL, logging.INFO))
logger.disabled = False


@asynccontextmanager
async def lifespan(_: FastAPI):
    if CLEANUP_ON_STARTUP:
        from .maintenance import run_cleanup

        try:
            run_cleanup()
        except Exception:
            logger.exception("Startup cleanup failed")

    stop = threading.Event()
    worker = None
    if config.BACKGROUND_CHECKS:
        worker = threading.Thread(target=run_background_checks, args=(stop,), name="sentinel-checks", daemon=True)
        worker.start()
    yield
    stop.set()
    if worker is not None:
        worker.join(timeout=5)


app = FastAPI(title="SentinelAI", lifespan=lifespan, root_path=config.ROOT_PATH)
app.include_router(workflow_router)
app.include_router(team_router)
# Registered before CORS so that rejected requests still carry CORS headers.
app.middleware("http")(guard_requests)
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def log_requests(request: Request, call_next):
    request_id = uuid4().hex[:12]
    started = time.perf_counter()
    response = await call_next(request)
    duration_ms = (time.perf_counter() - started) * 1000
    response.headers["X-Request-ID"] = request_id
    add_security_headers(response)
    logger.info(
        "request id=%s method=%s path=%s status=%s duration_ms=%.1f",
        request_id,
        request.method,
        request.url.path,
        response.status_code,
        duration_ms,
    )
    return response


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    logger.exception("Unhandled error method=%s path=%s", request.method, request.url.path)
    return JSONResponse(status_code=500, content={"detail": "Internal server error"})


INCIDENT_STATUSES = {"open", "investigating", "resolved"}
INCIDENT_SEVERITIES = {"critical", "warning", "info"}
PROJECT_ROOT = Path(__file__).resolve().parents[2]
DOWNLOADABLE_AGENT_FILES = {
    "agent.py": PROJECT_ROOT / "agent" / "agent.py",
    "requirements.txt": PROJECT_ROOT / "agent" / "requirements.txt",
    "sentinel-agent.exe": PROJECT_ROOT / "agent" / "dist" / "sentinel-agent.exe",
}


def tenant_clause(model, user: User):
    return model.organization_id == user.workspace_id


def machine_for_org(db: Session, user: User, machine_id: UUID | None):
    if machine_id is None:
        return None

    machine = (
        db.query(Machine)
        .filter(
            Machine.id == machine_id,
            tenant_clause(Machine, user),
        )
        .first()
    )
    if machine is None:
        raise HTTPException(status_code=404, detail="Machine not found")
    return machine


def serialize_machine(machine: Machine):
    return {
        "id": machine.id,
        "organization_id": machine.organization_id,
        "created_by_user_id": machine.created_by_user_id,
        "name": machine.name,
        "hostname": machine.hostname,
        "key_prefix": machine.key_prefix,
        "status": machine.status,
        "connection_status": connection_status(machine),
        "offline_since": machine.offline_since,
        "last_seen_at": machine.last_seen_at,
        "created_at": machine.created_at,
    }


def calculate_service_status(health: ServiceHealthCreate, limits: Thresholds = DEFAULTS):
    if not health.running:
        return "critical"

    if exceeds(health.process_cpu, limits.cpu_limit) or exceeds(health.process_memory, limits.memory_limit):
        return "warning"

    return "healthy"


def average(values):
    if not values:
        return None

    return round(sum(values) / len(values), 2)


def calculate_risk_level(score: int):
    if score >= 80:
        return "critical"

    if score >= 50:
        return "warning"

    return "healthy"


def metric_rate_per_hour(metrics, field_name):
    valid_metrics = [
        metric
        for metric in metrics
        if getattr(metric, field_name) is not None and metric.created_at is not None
    ]

    if len(valid_metrics) < 2:
        return None

    first_metric = valid_metrics[0]
    latest_metric = valid_metrics[-1]
    elapsed_seconds = (latest_metric.created_at - first_metric.created_at).total_seconds()

    if elapsed_seconds <= 0:
        return None

    return (getattr(latest_metric, field_name) - getattr(first_metric, field_name)) / (
        elapsed_seconds / 3600
    )


def format_duration(hours):
    if hours < 1:
        minutes = max(1, round(hours * 60))
        return f"{minutes} minute{'' if minutes == 1 else 's'}"

    if hours < 48:
        return f"{round(hours, 1)} hours"

    return f"{round(hours / 24, 1)} days"


def forecast_threshold_crossing(latest_metric, metrics, field_name, limit, label, max_hours):
    if limit >= 100 or max_hours <= 0:
        return None

    threshold = min(100, limit + 5)
    name = "CPU" if label == "cpu" else label.capitalize()
    if latest_metric is None or getattr(latest_metric, field_name) is None:
        return None

    rate = metric_rate_per_hour(metrics, field_name)

    if rate is None or rate <= 0:
        return None

    current_value = getattr(latest_metric, field_name)
    hours_until_threshold = (threshold - current_value) / rate

    if hours_until_threshold <= 0:
        return {
            "signal": label,
            "score": 25,
            "reason": f"{name} is already above the danger threshold at {current_value}%",
            "likely_failure_at": datetime.now(timezone.utc),
            "time_to_failure": "now",
        }

    if hours_until_threshold > max_hours:
        return None

    likely_failure_at = datetime.now(timezone.utc) + timedelta(hours=hours_until_threshold)
    score = 35 if hours_until_threshold <= 24 else 25 if hours_until_threshold <= 72 else 15

    return {
        "signal": label,
        "score": score,
        "reason": (
            f"{name} is rising {round(rate, 2)} percentage points/hour and may cross "
            f"{threshold}% in {format_duration(hours_until_threshold)}"
        ),
        "likely_failure_at": likely_failure_at,
        "time_to_failure": format_duration(hours_until_threshold),
    }


def build_prevention_steps(risk_level, predicted_failure):
    if risk_level == "healthy":
        return "Continue collecting telemetry; review trend reports after meaningful load changes."

    if predicted_failure == "disk saturation":
        return "Free disk space; rotate or compress logs; move high-growth data; increase volume size."

    if predicted_failure == "memory saturation":
        return "Inspect top memory processes; restart leaking services; raise memory limits or add capacity."

    if predicted_failure == "cpu saturation":
        return "Inspect high-CPU processes; reduce workload; scale the service; check recent deployments."

    return "Review recent error logs; inspect active incidents; prepare rollback or capacity mitigation."


def build_analysis_report(service_name, hostname, metrics, logs, open_incidents, limits: Thresholds = DEFAULTS):
    latest_metric = metrics[-1] if metrics else None
    avg_cpu = average([metric.cpu for metric in metrics])
    avg_memory = average([metric.memory for metric in metrics])
    avg_disk = average([metric.disk for metric in metrics if metric.disk is not None])
    error_logs = [log for log in logs if log.level in {"error", "critical"}]

    score = 0
    reasons = []
    forecasts = [
        forecast_threshold_crossing(latest_metric, metrics, "disk", limits.disk_limit, "disk", limits.forecast_hours),
        forecast_threshold_crossing(latest_metric, metrics, "memory", limits.memory_limit, "memory", limits.forecast_hours),
        forecast_threshold_crossing(latest_metric, metrics, "cpu", limits.cpu_limit, "cpu", limits.forecast_hours),
    ]
    forecasts = [forecast for forecast in forecasts if forecast is not None]

    if latest_metric and exceeds(latest_metric.cpu, limits.cpu_limit):
        score += 35
        reasons.append(f"CPU is high at {latest_metric.cpu}% (limit {limits.cpu_limit}%)")
    elif limits.cpu_limit < 100 and avg_cpu is not None and avg_cpu >= limits.cpu_limit - 15:
        score += 20
        reasons.append(f"Average CPU is elevated at {avg_cpu}%")

    if latest_metric and exceeds(latest_metric.memory, limits.memory_limit):
        score += 30
        reasons.append(f"Memory is high at {latest_metric.memory}% (limit {limits.memory_limit}%)")
    elif limits.memory_limit < 100 and avg_memory is not None and avg_memory >= limits.memory_limit - 10:
        score += 20
        reasons.append(f"Average memory is elevated at {avg_memory}%")

    if latest_metric and exceeds(latest_metric.disk, limits.disk_limit):
        score += 25
        reasons.append(f"Disk usage is high at {latest_metric.disk}% (limit {limits.disk_limit}%)")
    elif limits.disk_limit < 100 and avg_disk is not None and avg_disk >= limits.disk_limit - 5:
        score += 15
        reasons.append(f"Average disk usage is elevated at {avg_disk}%")

    counted_errors = max(0, len(error_logs) - limits.ignored_errors)
    if counted_errors:
        score += min(30, counted_errors * 10)
        reasons.append(f"{len(error_logs)} error or critical logs were seen recently")

    if open_incidents:
        score += min(25, len(open_incidents) * 15)
        reasons.append(f"{len(open_incidents)} active incidents are already open")

    for forecast in forecasts:
        score += forecast["score"]
        reasons.append(forecast["reason"])

    risk_score = min(score, 100)
    risk_level = calculate_risk_level(risk_score)
    strongest_forecast = (
        sorted(forecasts, key=lambda forecast: forecast["likely_failure_at"])[0]
        if forecasts
        else None
    )
    predicted_failure = None
    likely_failure_at = None
    time_to_failure = None

    if strongest_forecast:
        predicted_failure = f"{strongest_forecast['signal']} saturation"
        likely_failure_at = strongest_forecast["likely_failure_at"]
        time_to_failure = strongest_forecast["time_to_failure"]
    elif counted_errors:
        predicted_failure = "service instability"
    elif open_incidents:
        predicted_failure = "incident escalation"

    if not reasons:
        reasons.append("No strong risk signals found in the current window")

    if risk_level == "critical":
        recommendation = "Escalate now, inspect the service host, and review recent error logs."
    elif risk_level == "warning":
        recommendation = (
            "Watch closely, review recent logs, and prepare mitigation if resource usage keeps rising."
        )
    else:
        recommendation = "No immediate action required; continue monitoring."

    summary = f"{service_name} risk is {risk_level} ({risk_score}/100): " + "; ".join(reasons)
    prevention_steps = build_prevention_steps(risk_level, predicted_failure)

    return {
        "service_name": service_name,
        "hostname": hostname,
        "risk_level": risk_level,
        "risk_score": risk_score,
        "summary": summary,
        "recommendation": recommendation,
        "predicted_failure": predicted_failure,
        "likely_failure_at": likely_failure_at,
        "time_to_failure": time_to_failure,
        "prevention_steps": prevention_steps,
    }


def get_service_by_identity(
    db: Session,
    user: User,
    service_name: str,
    machine: Machine,
):
    return (
        db.query(Service)
        .filter(
            Service.organization_id == machine.organization_id,
            Service.machine_id == machine.id,
            Service.name == service_name,
        )
        .first()
    )


def touch_service(service: Service, hostname: str | None, process_name: str | None = None):
    if hostname is not None:
        service.hostname = hostname
    if process_name is not None:
        service.process_name = process_name
    service.last_seen_at = datetime.now(timezone.utc)


def upsert_service_for_write(
    db: Session,
    user: User,
    service_name: str,
    hostname: str | None,
    status: str | None = None,
    process_name: str | None = None,
    machine: Machine | None = None,
):
    if machine is None:
        raise ValueError("machine is required to upsert a service")

    service = get_service_by_identity(db, user, service_name, machine)
    if service is None:
        service = Service(
            user_id=user.id,
            organization_id=machine.organization_id,
            machine_id=machine.id,
            name=service_name,
            hostname=hostname,
            process_name=process_name,
            status=status or "unknown",
        )
        db.add(service)
    else:
        if status is not None:
            service.status = status
        if process_name is not None:
            service.process_name = process_name
        if hostname is not None:
            service.hostname = hostname
        service.user_id = user.id
        service.organization_id = machine.organization_id
    touch_service(service, hostname, process_name)
    return service


def get_incident_or_404(db: Session, incident_id: int, user: User):
    incident = (
        db.query(Incident)
        .filter(
            Incident.id == incident_id,
            tenant_clause(Incident, user),
        )
        .first()
    )

    if incident is None:
        raise HTTPException(status_code=404, detail="Incident not found")

    return incident


def get_report_or_404(db: Session, report_id: int, user: User):
    report = (
        db.query(AnalysisReport)
        .filter(
            AnalysisReport.id == report_id,
            tenant_clause(AnalysisReport, user),
        )
        .first()
    )

    if report is None:
        raise HTTPException(status_code=404, detail="Report not found")

    return report


def serialize_metric(metric: Metric | None):
    if metric is None:
        return None

    return {
        "id": metric.id,
        "service_name": metric.service_name,
        "cpu": metric.cpu,
        "memory": metric.memory,
        "disk": metric.disk,
        "network_sent": metric.network_sent,
        "network_recv": metric.network_recv,
        "load_average": metric.load_average,
        "uptime": metric.uptime,
        "hostname": metric.hostname,
        "operating_system": metric.operating_system,
        "created_at": metric.created_at,
    }


def serialize_service_summary(
    service: Service,
    latest_metric: Metric | None,
    open_incidents_count: int,
    machine: Machine | None = None,
):
    return {
        "id": service.id,
        "name": service.name,
        "hostname": service.hostname,
        "process_name": service.process_name,
        "status": service.status,
        "organization_id": service.organization_id,
        "machine_id": service.machine_id,
        "machine_name": machine.name if machine else None,
        "machine_hostname": machine.hostname if machine else None,
        "machine_connection": connection_status(machine) if machine else None,
        "created_at": service.created_at,
        "last_seen_at": service.last_seen_at,
        "latest_metric": serialize_metric(latest_metric),
        "open_incidents_count": open_incidents_count,
        "limits": thresholds_for(service)._asdict(),
    }


def get_service_or_404(db: Session, service_id: int, user: User) -> Service:
    service = db.query(Service).filter(Service.id == service_id, tenant_clause(Service, user)).first()
    if service is None:
        raise HTTPException(status_code=404, detail="Service not found")
    return service


def analysis_response(report: AnalysisReport, incident: Incident | None, metrics_count: int, logs_count: int):
    response = {
        "message": "Analysis report generated successfully",
        "report_id": report.id,
        "risk_level": report.risk_level,
        "risk_score": report.risk_score,
        "summary": report.summary,
        "recommendation": report.recommendation,
        "predicted_failure": report.predicted_failure,
        "likely_failure_at": report.likely_failure_at,
        "time_to_failure": report.time_to_failure,
        "prevention_steps": report.prevention_steps,
        "notification_sent": bool(report.notification_sent),
        "notification_error": report.notification_error,
        "metrics_count": metrics_count,
        "logs_count": logs_count,
    }
    if incident:
        response["incident_id"] = incident.id
    return response


def save_report(db: Session, user_id: int, machine: Machine, analysis: dict, target: str | None) -> AnalysisReport:
    """Refresh the latest report while the result is unchanged; add a row when it means something new."""
    now = utcnow()
    latest = (
        db.query(AnalysisReport)
        .filter(
            AnalysisReport.machine_id == machine.id,
            AnalysisReport.service_name == analysis["service_name"],
        )
        .order_by(AnalysisReport.created_at.desc(), AnalysisReport.id.desc())
        .first()
    )
    if (
        latest is not None
        and latest.risk_level == analysis["risk_level"]
        and abs(latest.risk_score - analysis["risk_score"]) <= 5
        and now - as_utc(latest.created_at) < timedelta(minutes=config.REPORT_COOLDOWN_MINUTES)
    ):
        for field, value in analysis.items():
            setattr(latest, field, value)
        latest.last_evaluated_at = now
        return latest

    report = AnalysisReport(
        user_id=user_id,
        organization_id=machine.organization_id,
        machine_id=machine.id,
        **analysis,
        notification_target=target,
        notification_sent=0,
        last_evaluated_at=now,
    )
    db.add(report)
    db.flush()
    return report


@app.get("/")
def root():
    return {"message": "SentinelAI Backend Running"}


@app.get("/health")
def health_check():
    return {
        "status": "ok",
        "service": "sentinel-ai-backend",
        "timestamp": datetime.now(timezone.utc),
    }


@app.get("/ready")
def readiness_check():
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except Exception:
        logger.exception("Readiness check failed")
        raise HTTPException(status_code=503, detail="Database unavailable")

    return {"status": "ready", "service": "sentinel-ai-backend"}


@app.get("/me", response_model=UserRead)
def get_me(current_user: User = Depends(get_current_user)):
    return serialize_user(current_user)


@app.get("/agent/verify")
def verify_agent_machine(
    machine: Machine = Depends(get_agent_machine),
    db: Session = Depends(get_db),
):
    organization = db.query(Organization).filter(Organization.id == machine.organization_id).first()
    if organization is None:
        raise HTTPException(status_code=401, detail="Machine organization not found")

    machine.last_seen_at = utcnow()
    db.commit()
    return {
        "name": machine.name,
        "organization_name": organization.name,
    }


@app.get("/machines")
def get_machines(
    current_user: User = Depends(get_current_user),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
):
    db = SessionLocal()
    try:
        machines = (
            db.query(Machine)
            .filter(tenant_clause(Machine, current_user))
            .order_by(Machine.created_at.desc(), Machine.id.desc())
            .offset(offset)
            .limit(limit)
            .all()
        )
        return [serialize_machine(machine) for machine in machines]
    finally:
        db.close()


@app.post("/machines", response_model=MachineCreateResponse)
def create_machine(
    payload: MachineCreate,
    current_user: User = Depends(require_admin),
):
    db = SessionLocal()
    try:
        organization_id = current_user.workspace_id
        existing_machine = (
            db.query(Machine)
            .filter(
                Machine.organization_id == organization_id,
                Machine.name == payload.name,
                Machine.hostname == payload.hostname,
            )
            .first()
        )
        if existing_machine is not None:
            raise HTTPException(status_code=409, detail="Machine already exists")

        machine_api_key = create_machine_api_key()
        machine = Machine(
            organization_id=organization_id,
            created_by_user_id=current_user.id,
            name=payload.name,
            hostname=payload.hostname,
            api_key_hash=hash_machine_api_key(machine_api_key),
            key_prefix=machine_api_key[:19],
            status="pending",
        )
        db.add(machine)
        db.commit()
        db.refresh(machine)

        return {
            "machine": serialize_machine(machine),
            "machine_api_key": machine_api_key,
        }
    finally:
        db.close()


@app.post("/machines/{machine_id}/rotate-key")
def rotate_machine_key(
    machine_id: UUID,
    current_user: User = Depends(require_admin),
):
    db = SessionLocal()
    try:
        machine = (
            db.query(Machine)
            .filter(
                Machine.id == machine_id,
                tenant_clause(Machine, current_user),
            )
            .first()
        )
        if machine is None:
            raise HTTPException(status_code=404, detail="Machine not found")

        if machine.status == "revoked":
            raise HTTPException(
                status_code=409,
                detail="Machine is revoked. Reactivate it before issuing a new key.",
            )

        new_machine_api_key = create_machine_api_key()
        machine.api_key_hash = hash_machine_api_key(new_machine_api_key)
        machine.key_prefix = new_machine_api_key[:19]
        db.commit()
        db.refresh(machine)

        return {
            "machine": serialize_machine(machine),
            "machine_api_key": new_machine_api_key,
        }
    finally:
        db.close()


@app.post("/machines/{machine_id}/reactivate", response_model=MachineCreateResponse)
def reactivate_machine(
    machine_id: UUID,
    current_user: User = Depends(require_admin),
):
    db = SessionLocal()
    try:
        machine = (
            db.query(Machine)
            .filter(
                Machine.id == machine_id,
                tenant_clause(Machine, current_user),
            )
            .first()
        )
        if machine is None:
            raise HTTPException(status_code=404, detail="Machine not found")

        if machine.status != "revoked":
            raise HTTPException(status_code=409, detail="Machine is not revoked")

        new_machine_api_key = create_machine_api_key()
        machine.api_key_hash = hash_machine_api_key(new_machine_api_key)
        machine.key_prefix = new_machine_api_key[:19]
        machine.status = "pending"
        db.commit()
        db.refresh(machine)

        return {
            "machine": serialize_machine(machine),
            "machine_api_key": new_machine_api_key,
        }
    finally:
        db.close()


@app.delete("/machines/{machine_id}")
def revoke_machine(
    machine_id: UUID,
    current_user: User = Depends(require_admin),
):
    db = SessionLocal()
    try:
        machine = (
            db.query(Machine)
            .filter(
                Machine.id == machine_id,
                Machine.organization_id == current_user.workspace_id,
            )
            .first()
        )
        if machine is None:
            raise HTTPException(status_code=404, detail="Machine not found")

        machine.status = "revoked"
        mark_recovered(db, machine, "Machine was revoked.")
        db.commit()
        return {"message": "Machine revoked", "machine_id": machine.id}
    finally:
        db.close()


@app.get("/metrics")
def get_metrics(
    current_user: User = Depends(get_current_user),
    service_name: str | None = None,
    hostname: str | None = None,
    machine_id: UUID | None = None,
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
):
    db = SessionLocal()
    try:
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
    finally:
        db.close()


@app.post("/metrics")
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


@app.get("/services")
def get_services(
    current_user: User = Depends(get_current_user),
    machine_id: UUID | None = None,
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
):
    db = SessionLocal()
    try:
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
    finally:
        db.close()


@app.get("/services/{service_id}")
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
    }


@app.put("/services/{service_id}/limits")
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
    db.commit()
    return thresholds_for(service)._asdict()


@app.post("/services/health")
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


@app.get("/incidents")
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


@app.get("/incidents/{incident_id}")
def get_incident(incident_id: int, current_user: User = Depends(get_current_user)):
    db = SessionLocal()
    try:
        return get_incident_or_404(db, incident_id, current_user)
    finally:
        db.close()


@app.patch("/incidents/{incident_id}/status")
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


@app.get("/incidents/{incident_id}/context")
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


@app.get("/logs")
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
):
    db = SessionLocal()
    try:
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
            }
            for log, machine_row in rows
        ]
    finally:
        db.close()


@app.post("/logs")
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


@app.get("/reports")
def get_reports(
    current_user: User = Depends(get_current_user),
    service_name: str | None = None,
    machine_id: UUID | None = None,
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
):
    db = SessionLocal()
    try:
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
    finally:
        db.close()


@app.get("/reports/{report_id}")
def get_report(report_id: int, current_user: User = Depends(get_current_user)):
    db = SessionLocal()
    try:
        return get_report_or_404(db, report_id, current_user)
    finally:
        db.close()


@app.post("/analysis/run")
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


@app.post("/reports/{report_id}/notification/sent")
def mark_report_notification_sent(
    report_id: int,
    current_user: User = Depends(get_current_user),
):
    db = SessionLocal()
    try:
        report = get_report_or_404(db, report_id, current_user)

        report.notification_sent = 1
        db.commit()
        db.refresh(report)

        return {
            "message": "Report notification marked as sent",
            "id": report.id,
            "notification_sent": bool(report.notification_sent),
        }
    finally:
        db.close()


@app.get("/install-agent.sh")
def download_installer():
    installer_path = PROJECT_ROOT / "scripts" / "install-agent.sh"

    if not installer_path.exists():
        raise HTTPException(status_code=404, detail="Installer not found")

    return FileResponse(
        installer_path,
        media_type="text/x-shellscript",
        filename="install-agent.sh",
    )


@app.get("/downloads/agent/{filename}")
def download_agent_file(filename: str):
    file_path = DOWNLOADABLE_AGENT_FILES.get(filename)

    if file_path is None or not file_path.exists():
        raise HTTPException(status_code=404, detail="Agent file not found")

    if filename.endswith(".exe"):
        media_type = "application/octet-stream"
    elif filename.endswith(".py"):
        media_type = "text/x-python"
    else:
        media_type = "text/plain"
    return FileResponse(file_path, media_type=media_type, filename=filename)
