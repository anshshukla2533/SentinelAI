from sqlalchemy import JSON, Boolean, Column, DateTime, ForeignKey, Integer, String, Uuid
from sqlalchemy.sql import false, func

from app.core.time import utcnow
from app.database.base import Base


class Incident(Base):
    __tablename__ = "incidents"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    organization_id = Column("org_id", String(255), ForeignKey("organizations.id"), nullable=False, index=True)
    machine_id = Column(Uuid, ForeignKey("machines.id"), nullable=False, index=True)
    service_id = Column(Integer, ForeignKey("services.id"), nullable=True, index=True)
    service_name = Column(String, nullable=False, index=True)
    title = Column(String, nullable=False)
    severity = Column(String, nullable=False)
    status = Column(String, nullable=False, default="open", index=True)
    # What raised the incident: "health", "analysis", "offline", "uptime", or "certificate". Each source resolves only its own.
    source = Column(String(20), nullable=False, default="health", server_default="health")
    created_at = Column(DateTime(timezone=True), default=utcnow, server_default=func.now())
    resolved_at = Column(DateTime(timezone=True), nullable=True)
    assignee_user_id = Column(Integer, nullable=True)
    # The text of each runbook step that was checked off.
    done_steps = Column(JSON, nullable=True)


class IncidentEvent(Base):
    __tablename__ = "incident_events"

    id = Column(Integer, primary_key=True)
    incident_id = Column(Integer, ForeignKey("incidents.id"), nullable=False, index=True)
    kind = Column(String(20), nullable=False)
    message = Column(String(2000), nullable=False)
    actor = Column(String(320), nullable=True)
    # Shown on the public status page.
    public = Column(Boolean, nullable=False, default=False, server_default=false())
    created_at = Column(DateTime(timezone=True), nullable=False)


class MaintenanceWindow(Base):
    __tablename__ = "maintenance_windows"

    id = Column(Integer, primary_key=True)
    organization_id = Column("org_id", String(255), ForeignKey("organizations.id"), nullable=False, index=True)
    machine_id = Column(Uuid, ForeignKey("machines.id"), nullable=False, index=True)
    created_by_user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    # Empty means the whole machine.
    service_name = Column(String(120), nullable=True)
    reason = Column(String(255), nullable=False)
    starts_at = Column(DateTime(timezone=True), nullable=False)
    ends_at = Column(DateTime(timezone=True), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class AnalysisReport(Base):
    __tablename__ = "analysis_reports"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    organization_id = Column("org_id", String(255), ForeignKey("organizations.id"), nullable=False, index=True)
    machine_id = Column(Uuid, ForeignKey("machines.id"), nullable=False, index=True)
    service_name = Column(String, nullable=False, index=True)
    hostname = Column(String, nullable=True, index=True)
    risk_level = Column(String, nullable=False, index=True)
    risk_score = Column(Integer, nullable=False)
    summary = Column(String, nullable=False)
    recommendation = Column(String, nullable=False)
    predicted_failure = Column(String, nullable=True)
    likely_failure_at = Column(DateTime(timezone=True), nullable=True)
    time_to_failure = Column(String, nullable=True)
    prevention_steps = Column(String, nullable=True)
    notification_target = Column(String, nullable=True)
    notification_sent = Column(Integer, nullable=False, default=0)
    notification_error = Column(String, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, server_default=func.now(), index=True)
    last_evaluated_at = Column(DateTime(timezone=True), nullable=True)
