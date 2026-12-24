import uuid

from sqlalchemy import JSON, Boolean, Column, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, Uuid
from sqlalchemy.sql import false, func

from app.database.base import Base


class Service(Base):
    __tablename__ = "services"
    __table_args__ = (
        UniqueConstraint("machine_id", "name", name="uq_services_machine_name"),
    )

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    organization_id = Column("org_id", String(255), ForeignKey("organizations.id"), nullable=False, index=True)
    machine_id = Column(Uuid, ForeignKey("machines.id"), nullable=False, index=True)
    name = Column(String, nullable=False, index=True)
    hostname = Column(String, nullable=True, index=True)
    process_name = Column(String, nullable=True)
    status = Column(String, nullable=False, default="unknown")
    # Own alert limits. Null uses the default in thresholds.py.
    cpu_limit = Column(Integer, nullable=True)
    memory_limit = Column(Integer, nullable=True)
    disk_limit = Column(Integer, nullable=True)
    ignored_errors = Column(Integer, nullable=True)
    forecast_hours = Column(Integer, nullable=True)
    tags = Column(JSON, nullable=True)
    # Also compare with what is usual at this time of day, see baseline.py.
    adaptive = Column(Boolean, nullable=False, default=False, server_default=false())
    runbook = Column(Text, nullable=True)
    # Set only for services on the public status page.
    public_name = Column(String(120), nullable=True)
    last_seen_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class ServiceDependency(Base):
    """`service_id` needs `depends_on_id` to work."""

    __tablename__ = "service_dependencies"
    __table_args__ = (UniqueConstraint("service_id", "depends_on_id", name="uq_service_dependencies_pair"),)

    id = Column(Integer, primary_key=True)
    organization_id = Column("org_id", String(255), ForeignKey("organizations.id"), nullable=False, index=True)
    service_id = Column(Integer, ForeignKey("services.id"), nullable=False)
    depends_on_id = Column(Integer, ForeignKey("services.id"), nullable=False)


class Machine(Base):
    __tablename__ = "machines"

    id = Column(Uuid, primary_key=True, default=uuid.uuid4, index=True)
    organization_id = Column("org_id", String(255), ForeignKey("organizations.id"), nullable=False, index=True)
    name = Column(String, nullable=False, index=True)
    hostname = Column(String, nullable=False, index=True)
    api_key_hash = Column("machine_code_hash", String(128), nullable=False, unique=True, index=True)
    key_prefix = Column("code_prefix", String(32), nullable=False, index=True)
    status = Column(String, nullable=False, default="pending")
    created_by_user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    last_seen_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    # Set once when the offline check opens an incident; cleared by the next heartbeat.
    offline_since = Column(DateTime(timezone=True), nullable=True)
    # Sent by the agent. Null for agents from before versions were reported.
    agent_version = Column(String(40), nullable=True)
    # For incidents about the machine itself, and for services without their own.
    runbook = Column(Text, nullable=True)
