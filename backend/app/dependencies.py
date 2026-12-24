"""Which services need which. Used to show what else an incident affects and what may have caused it."""

from collections import defaultdict

from sqlalchemy.orm import Session

from .incidents import ACTIVE_STATUSES
from .models import Incident, Machine, Service, ServiceDependency
from .offline import connection_status


def _links(db: Session, organization_id: str) -> list[tuple[int, int]]:
    return [
        (service_id, depends_on_id)
        for service_id, depends_on_id in db.query(ServiceDependency.service_id, ServiceDependency.depends_on_id).filter(
            ServiceDependency.organization_id == organization_id
        )
    ]


def reachable(start: set[int], links: list[tuple[int, int]]) -> dict[int, int]:
    """Follow links from `start`. Returns the number of steps to each service. Loops are fine."""
    onward = defaultdict(set)
    for source, target in links:
        onward[source].add(target)
    steps, edge, distance = {}, set(start), 0
    while edge:
        distance += 1
        edge = {target for source in edge for target in onward[source]} - start - steps.keys()
        steps.update(dict.fromkeys(edge, distance))
    return steps


def _describe(db: Session, organization_id: str, steps: dict[int, int]) -> list[dict]:
    if not steps:
        return []
    rows = (
        db.query(Service, Machine)
        .join(Machine, Machine.id == Service.machine_id)
        .filter(Service.organization_id == organization_id, Service.id.in_(steps))
    )
    active: dict[int, int] = {}
    for service_id, incident_id in (
        db.query(Incident.service_id, Incident.id)
        .filter(Incident.service_id.in_(steps), Incident.status.in_(ACTIVE_STATUSES))
        .order_by(Incident.id)
    ):
        active[service_id] = incident_id
    found = []
    for service, machine in rows:
        connection = connection_status(machine)
        found.append(
            {
                "id": service.id,
                "name": service.name,
                "machine_name": machine.name,
                # The last known health means nothing once the machine is silent.
                "status": connection if connection in {"offline", "revoked"} else service.status,
                "incident_id": active.get(service.id),
                "direct": steps[service.id] == 1,
            }
        )
    return sorted(found, key=lambda item: (steps[item["id"]], item["name"], item["id"]))


def needs(db: Session, organization_id: str, service_ids: set[int]) -> list[dict]:
    """Everything these services depend on, directly or through others."""
    return _describe(db, organization_id, reachable(service_ids, _links(db, organization_id)))


def needed_by(db: Session, organization_id: str, service_ids: set[int]) -> list[dict]:
    """Everything that stops working properly when these services fail."""
    links = [(target, source) for source, target in _links(db, organization_id)]
    return _describe(db, organization_id, reachable(service_ids, links))


def around_incident(db: Session, incident: Incident) -> dict:
    if incident.service_id is not None:
        services = {incident.service_id}
    else:
        services = {row[0] for row in db.query(Service.id).filter(Service.machine_id == incident.machine_id)}
    troubled = [
        item
        for item in needs(db, incident.organization_id, services)
        if item["incident_id"] is not None or item["status"] == "offline"
    ]
    return {"affects": needed_by(db, incident.organization_id, services), "possible_causes": troubled}
