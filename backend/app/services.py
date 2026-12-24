"""Finding, updating, and serializing the services a machine reports."""

from datetime import datetime, timezone

from sqlalchemy.orm import Session

from .models import Machine, Metric, Service, User
from .offline import connection_status
from .thresholds import thresholds_for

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
        "tags": service.tags or [],
    }
