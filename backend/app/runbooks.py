"""Runbooks are plain text. Lines that start with "- [ ]" become steps to check off in an incident."""

import re

from sqlalchemy.orm import Session

from .models import Incident, Machine, Service

STEP_PATTERN = re.compile(r"^\s*[-*] \[[ xX]?\]\s+(\S.*?)\s*$", re.MULTILINE)


def steps_of(runbook: str | None) -> list[str]:
    return list(dict.fromkeys(STEP_PATTERN.findall(runbook or "")))


def runbook_for(db: Session, incident: Incident) -> str | None:
    """The runbook of the service, or else the one of its machine."""
    service = db.get(Service, incident.service_id) if incident.service_id is not None else None
    if service is not None and service.runbook:
        return service.runbook
    return db.get(Machine, incident.machine_id).runbook
