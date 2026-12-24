"""Workspace scoping. Every lookup here answers 404 for rows from another workspace."""

from uuid import UUID

from fastapi import HTTPException
from sqlalchemy.orm import Session

from .models import AnalysisReport, Incident, Machine, Service, User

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


def get_service_or_404(db: Session, service_id: int, user: User) -> Service:
    service = db.query(Service).filter(Service.id == service_id, tenant_clause(Service, user)).first()
    if service is None:
        raise HTTPException(status_code=404, detail="Service not found")
    return service
