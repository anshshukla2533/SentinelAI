import logging
import smtplib
import time
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from pathlib import Path
from uuid import UUID, uuid4

from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException, Query, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from sqlalchemy import and_, func, or_, text
from sqlalchemy.orm import Session

from .auth import (
    create_machine_api_key,
    get_db,
    get_agent_machine,
    get_agent_user,
    get_current_user,
    hash_machine_api_key,
    serialize_user,
)
from .core.config import ALLOWED_ORIGINS, CLEANUP_ON_STARTUP, LOG_LEVEL, get_smtp_settings, validate_config
from .database import Base, SessionLocal, engine
from .migrations import upgrade_database
from .models import AnalysisReport, Incident, LogEntry, Machine, Metric, Organization, Service, User
from .schemas.log import LOG_LEVELS
from .schemas import (
    AnalysisRequest,
    MachineCreate,
    MachineCreateResponse,
    MachineRead,
    IncidentStatusUpdate,
    LogEntryCreate,
    MetricCreate,
    OrganizationUpdate,
    ServiceHealthCreate,
    UserRead,
)

validate_config()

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

app = FastAPI(title="SentinelAI")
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


@app.on_event("startup")
def run_startup_cleanup():
    if not CLEANUP_ON_STARTUP:
        return
    from .maintenance import run_cleanup

    try:
        run_cleanup()
    except Exception:
        logger.exception("Startup cleanup failed")


INCIDENT_STATUSES = {"open", "investigating", "resolved"}
INCIDENT_SEVERITIES = {"critical", "warning", "info"}
PROJECT_ROOT = Path(__file__).resolve().parents[2]
DOWNLOADABLE_AGENT_FILES = {
    "agent.py": PROJECT_ROOT / "agent" / "agent.py",
    "requirements.txt": PROJECT_ROOT / "agent" / "requirements.txt",
    "sentinel-agent.exe": PROJECT_ROOT / "agent" / "dist" / "sentinel-agent.exe",
}


def tenant_organization_id(user: User) -> str:
    if not user.default_organization_id:
        raise HTTPException(status_code=403, detail="No active Clerk organization")
    return user.default_organization_id


def tenant_clause(model, user: User):
    if hasattr(model, "user_id"):
        return model.user_id == user.id
    if hasattr(model, "created_by_user_id"):
        return model.created_by_user_id == user.id
    return model.organization_id == tenant_organization_id(user)


def machine_for_org(db: Session, user: User, machine_id: UUID | None):
    if machine_id is None:
        return None

    machine = (
        db.query(Machine)
        .filter(
            Machine.id == machine_id,
            Machine.created_by_user_id == user.id,
        )
        .first()
    )
    if machine is None:
        raise HTTPException(status_code=404, detail="Machine not found")
    return machine


def serialize_organization(organization: Organization):
    return {
        "id": organization.id,
        "name": organization.name,
        "created_at": organization.created_at,
    }


def serialize_machine(machine: Machine):
    return {
        "id": machine.id,
        "organization_id": machine.organization_id,
        "created_by_user_id": machine.created_by_user_id,
        "name": machine.name,
        "hostname": machine.hostname,
        "key_prefix": machine.key_prefix,
        "status": machine.status,
        "last_seen_at": machine.last_seen_at,
        "created_at": machine.created_at,
    }


def ensure_organization_for_user(db: Session, user: User, organization_name: str | None = None) -> Organization:
    organization = None
    if user.default_organization_id:
        organization = db.query(Organization).filter(Organization.id == user.default_organization_id).first()

    if organization is None:
        organization_id = f"user_{user.id}"
        organization = db.query(Organization).filter(Organization.id == organization_id).first()
        if organization is None:
            organization = Organization(
                id=organization_id,
                name=organization_name or f"{user.email}'s workspace",
            )
            db.add(organization)
            db.flush()

    if user.default_organization_id != organization.id:
        user.default_organization_id = organization.id
        db.flush()

    return organization


def calculate_service_status(health: ServiceHealthCreate):
    if not health.running:
        return "critical"

    if (
        (health.process_cpu is not None and health.process_cpu >= 90)
        or (health.process_memory is not None and health.process_memory >= 90)
    ):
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
        return f"{max(1, round(hours * 60))} minutes"

    if hours < 48:
        return f"{round(hours, 1)} hours"

    return f"{round(hours / 24, 1)} days"


def forecast_threshold_crossing(latest_metric, metrics, field_name, threshold, label):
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
            "reason": f"{label} is already above the danger threshold at {current_value}%",
            "likely_failure_at": datetime.now(timezone.utc),
            "time_to_failure": "now",
        }

    if hours_until_threshold > 168:
        return None

    likely_failure_at = datetime.now(timezone.utc) + timedelta(hours=hours_until_threshold)
    score = 35 if hours_until_threshold <= 24 else 25 if hours_until_threshold <= 72 else 15

    return {
        "signal": label,
        "score": score,
        "reason": (
            f"{label} is rising {round(rate, 2)} percentage points/hour and may cross "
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

    if predicted_failure == "memory exhaustion":
        return "Inspect top memory processes; restart leaking services; raise memory limits or add capacity."

    if predicted_failure == "cpu saturation":
        return "Inspect high-CPU processes; reduce workload; scale the service; check recent deployments."

    return "Review recent error logs; inspect active incidents; prepare rollback or capacity mitigation."


def build_analysis_report(service_name, hostname, metrics, logs, open_incidents):
    latest_metric = metrics[-1] if metrics else None
    avg_cpu = average([metric.cpu for metric in metrics])
    avg_memory = average([metric.memory for metric in metrics])
    avg_disk = average([metric.disk for metric in metrics if metric.disk is not None])
    error_logs = [log for log in logs if log.level in {"error", "critical"}]

    score = 0
    reasons = []
    forecasts = [
        forecast_threshold_crossing(latest_metric, metrics, "disk", 95, "disk"),
        forecast_threshold_crossing(latest_metric, metrics, "memory", 95, "memory"),
        forecast_threshold_crossing(latest_metric, metrics, "cpu", 95, "cpu"),
    ]
    forecasts = [forecast for forecast in forecasts if forecast is not None]

    if latest_metric and latest_metric.cpu >= 90:
        score += 35
        reasons.append(f"CPU is high at {latest_metric.cpu}%")
    elif avg_cpu is not None and avg_cpu >= 75:
        score += 20
        reasons.append(f"Average CPU is elevated at {avg_cpu}%")

    if latest_metric and latest_metric.memory >= 90:
        score += 30
        reasons.append(f"Memory is high at {latest_metric.memory}%")
    elif avg_memory is not None and avg_memory >= 80:
        score += 20
        reasons.append(f"Average memory is elevated at {avg_memory}%")

    if latest_metric and latest_metric.disk is not None and latest_metric.disk >= 90:
        score += 25
        reasons.append(f"Disk usage is high at {latest_metric.disk}%")
    elif avg_disk is not None and avg_disk >= 85:
        score += 15
        reasons.append(f"Average disk usage is elevated at {avg_disk}%")

    if error_logs:
        score += min(30, len(error_logs) * 10)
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
    elif error_logs:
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


def send_report_email(report: AnalysisReport):
    if not report.notification_target or report.risk_level == "healthy":
        return None

    smtp = get_smtp_settings()
    if smtp is None:
        return "SMTP is not configured"
    if not smtp["host"] or not (1 <= smtp["port"] <= 65535) or smtp["timeout"] <= 0:
        return "SMTP is not configured correctly"

    subject = f"SentinelAI {report.risk_level.upper()} risk: {report.service_name}"
    body = "\n".join(
        [
            report.summary,
            "",
            f"Predicted failure: {report.predicted_failure or 'No specific failure predicted'}",
            f"Likely failure time: {report.likely_failure_at or 'Unknown'}",
            f"Time to failure: {report.time_to_failure or 'Unknown'}",
            f"Recommended action: {report.recommendation}",
            f"Prevention steps: {report.prevention_steps}",
        ]
    )

    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = smtp["from"]
    message["To"] = report.notification_target
    message.set_content(body)

    try:
        with smtplib.SMTP(smtp["host"], smtp["port"], timeout=smtp["timeout"]) as client:
            if smtp["use_tls"]:
                client.starttls()

            if smtp["user"] and smtp["password"]:
                client.login(smtp["user"], smtp["password"])

            client.send_message(message)
    except Exception as error:
        return str(error)

    return None


def send_report_email_background(report_id: int):
    db = SessionLocal()
    try:
        report = db.query(AnalysisReport).filter(AnalysisReport.id == report_id).first()
        if report is None:
            return
        error = send_report_email(report)
        report.notification_sent = 0 if error else 1
        report.notification_error = error
        db.commit()
    except Exception:
        db.rollback()
        logger.exception("Report email task failed report_id=%s", report_id)
    finally:
        db.close()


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


def resolve_open_incidents(db: Session, service: Service):
    resolved_at = datetime.now(timezone.utc)
    incidents = (
        db.query(Incident)
        .filter(
            Incident.user_id == service.user_id,
            Incident.organization_id == service.organization_id,
            Incident.machine_id == service.machine_id,
            Incident.service_id == service.id,
            Incident.status.in_(["open", "investigating"]),
        )
        .all()
    )
    for incident in incidents:
        incident.status = "resolved"
        incident.resolved_at = resolved_at
    return incidents


def create_incident_if_needed(db: Session, service: Service, status: str):
    if status == "healthy":
        return None

    existing_incident = (
        db.query(Incident)
        .filter(
            Incident.user_id == service.user_id,
            Incident.organization_id == service.organization_id,
            Incident.machine_id == service.machine_id,
            Incident.service_id == service.id,
            Incident.status.in_(["open", "investigating"]),
        )
        .first()
    )

    if existing_incident:
        return existing_incident

    incident = Incident(
        user_id=service.user_id,
        organization_id=service.organization_id,
        machine_id=service.machine_id,
        service_id=service.id,
        service_name=service.name,
        title=f"{service.name} is {status}",
        severity=status,
        status="open",
    )
    db.add(incident)
    return incident


def get_incident_or_404(db: Session, incident_id: int, user: User):
    incident = (
        db.query(Incident)
        .filter(
            Incident.id == incident_id,
            Incident.user_id == user.id,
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
            AnalysisReport.user_id == user.id,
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
        "created_at": service.created_at,
        "last_seen_at": service.last_seen_at,
        "latest_metric": serialize_metric(latest_metric),
        "open_incidents_count": open_incidents_count,
    }


def serialize_incident(incident: Incident):
    return {
        "id": incident.id,
        "user_id": incident.user_id,
        "organization_id": incident.organization_id,
        "machine_id": incident.machine_id,
        "service_id": incident.service_id,
        "service_name": incident.service_name,
        "title": incident.title,
        "severity": incident.severity,
        "status": incident.status,
        "created_at": incident.created_at,
        "resolved_at": incident.resolved_at,
    }


def serialize_report(report: AnalysisReport):
    return {
        "id": report.id,
        "user_id": report.user_id,
        "organization_id": report.organization_id,
        "machine_id": report.machine_id,
        "service_name": report.service_name,
        "hostname": report.hostname,
        "risk_level": report.risk_level,
        "risk_score": report.risk_score,
        "summary": report.summary,
        "recommendation": report.recommendation,
        "predicted_failure": report.predicted_failure,
        "likely_failure_at": report.likely_failure_at,
        "time_to_failure": report.time_to_failure,
        "prevention_steps": report.prevention_steps,
        "notification_target": report.notification_target,
        "notification_sent": report.notification_sent,
        "notification_error": report.notification_error,
        "created_at": report.created_at,
    }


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


@app.get("/organizations/current")
def get_current_organization(current_user: User = Depends(get_current_user)):
    db = SessionLocal()
    try:
        organization = ensure_organization_for_user(db, current_user)
        db.commit()
        return serialize_organization(organization)
    finally:
        db.close()


@app.patch("/organizations/current")
def update_current_organization(
    payload: OrganizationUpdate,
    current_user: User = Depends(get_current_user),
):
    name = payload.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="Organization name cannot be empty")

    db = SessionLocal()
    try:
        organization = ensure_organization_for_user(db, current_user)
        # Only the organization owner may change organization settings.
        # All current organizations are personal (owner id is user_<user id>).
        if organization.id != f"user_{current_user.id}":
            raise HTTPException(
                status_code=403,
                detail="Only organization owners or admins can rename the organization",
            )

        organization.name = name
        db.commit()
        db.refresh(organization)
        return serialize_organization(organization)
    finally:
        db.close()


@app.get("/agent/verify")
def verify_agent_machine(
    machine: Machine = Depends(get_agent_machine),
    db: Session = Depends(get_db),
):
    organization = db.query(Organization).filter(Organization.id == machine.organization_id).first()
    if organization is None:
        raise HTTPException(status_code=401, detail="Machine organization not found")

    machine.status = "active"
    machine.last_seen_at = datetime.now(timezone.utc)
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
    current_user: User = Depends(get_current_user),
):
    db = SessionLocal()
    try:
        organization = ensure_organization_for_user(db, current_user)
        organization_id = organization.id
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
    current_user: User = Depends(get_current_user),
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
    current_user: User = Depends(get_current_user),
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
    current_user: User = Depends(get_current_user),
):
    db = SessionLocal()
    try:
        machine = (
            db.query(Machine)
            .filter(
                Machine.id == machine_id,
                Machine.organization_id == tenant_organization_id(current_user),
            )
            .first()
        )
        if machine is None:
            raise HTTPException(status_code=404, detail="Machine not found")

        machine.status = "revoked"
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
                Metric.organization_id == tenant_organization_id(current_user),
                Machine.organization_id == tenant_organization_id(current_user),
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


@app.post("/services/health")
def report_service_health(
    health: ServiceHealthCreate,
    agent_user: User = Depends(get_agent_user),
    agent_machine: Machine = Depends(get_agent_machine),
):
    db: Session = SessionLocal()
    try:
        status_value = calculate_service_status(health)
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
        resolved_incidents = []
        if status_value == "healthy":
            resolved_incidents = resolve_open_incidents(db, service)
        incident = create_incident_if_needed(db, service, status_value)
        db.commit()
        db.refresh(service)

        response = {
            "message": "Service health stored successfully",
            "service_id": service.id,
            "status": service.status,
        }

        if incident:
            db.refresh(incident)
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
        incident.status = status_update.status

        if status_update.status == "resolved":
            incident.resolved_at = datetime.now(timezone.utc)
        else:
            incident.resolved_at = None

        db.commit()
        db.refresh(incident)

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

        metrics = (
            db.query(Metric)
            .filter(
                tenant_clause(Metric, current_user),
                Metric.service_name == incident.service_name,
                Metric.created_at >= window_start,
                Metric.created_at <= window_end,
            )
            .order_by(Metric.created_at.asc())
            .all()
        )
        if incident.machine_id is not None:
            metrics = [metric for metric in metrics if metric.machine_id == incident.machine_id]
        logs = (
            db.query(LogEntry)
            .filter(
                tenant_clause(LogEntry, current_user),
                LogEntry.service_name == incident.service_name,
                LogEntry.created_at >= window_start,
                LogEntry.created_at <= window_end,
            )
            .order_by(LogEntry.created_at.desc())
            .all()
        )
        if incident.machine_id is not None:
            logs = [log for log in logs if log.machine_id == incident.machine_id]

        return {
            "incident": incident,
            "window_start": window_start,
            "window_end": window_end,
            "metrics_count": len(metrics),
            "logs_count": len(logs),
            "metrics": metrics,
            "logs": logs,
        }
    finally:
        db.close()


@app.get("/logs")
def get_logs(
    current_user: User = Depends(get_current_user),
    service_name: str | None = None,
    hostname: str | None = None,
    level: str | None = None,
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
                LogEntry.organization_id == tenant_organization_id(current_user),
                Machine.organization_id == tenant_organization_id(current_user),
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
            )
            .all()
        )

        analysis = build_analysis_report(
            request.service_name,
            request.hostname,
            metrics,
            logs,
            open_incidents,
        )
        report = AnalysisReport(
            user_id=agent_user.id,
            organization_id=agent_machine.organization_id,
            machine_id=agent_machine.id,
            **analysis,
            notification_target=request.notification_target,
            notification_sent=0,
        )
        db.add(report)

        incident = None
        if analysis["risk_level"] in {"warning", "critical"}:
            service = get_service_by_identity(
                db,
                agent_user,
                request.service_name,
                agent_machine,
            )

            if service is None:
                service = Service(
                    user_id=agent_user.id,
                    organization_id=agent_machine.organization_id,
                    machine_id=agent_machine.id,
                    name=request.service_name,
                    hostname=request.hostname,
                    status=analysis["risk_level"],
                )
                db.add(service)
                db.flush()
            else:
                service.status = analysis["risk_level"]
                touch_service(service, request.hostname)

            incident = create_incident_if_needed(db, service, analysis["risk_level"])
        elif analysis["risk_level"] == "healthy":
            service = get_service_by_identity(
                db,
                agent_user,
                request.service_name,
                agent_machine,
            )
            if service is not None:
                resolve_open_incidents(db, service)

        db.commit()
        db.refresh(report)

        if report.notification_target and report.risk_level != "healthy":
            background_tasks.add_task(send_report_email_background, report.id)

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
            "metrics_count": len(metrics),
            "logs_count": len(logs),
        }

        if incident:
            db.refresh(incident)
            response["incident_id"] = incident.id

        return response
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
