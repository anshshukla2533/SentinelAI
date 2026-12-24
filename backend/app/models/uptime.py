from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Index, Integer, String
from sqlalchemy.sql import false

from app.database.base import Base


class UptimeCheck(Base):
    __tablename__ = "uptime_checks"

    id = Column(Integer, primary_key=True)
    organization_id = Column("org_id", String(255), ForeignKey("organizations.id"), nullable=False, index=True)
    service_id = Column(Integer, ForeignKey("services.id"), nullable=False, unique=True)
    created_by_user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    url = Column(String(2048), nullable=False)
    # Failures in a row.
    failures = Column(Integer, nullable=False, default=0, server_default="0")
    last_checked_at = Column(DateTime(timezone=True), nullable=True)
    tls_expires_at = Column(DateTime(timezone=True), nullable=True)


class UptimeResult(Base):
    __tablename__ = "uptime_results"
    __table_args__ = (Index("ix_uptime_results_check_created", "check_id", "created_at"),)

    id = Column(Integer, primary_key=True)
    organization_id = Column("org_id", String(255), ForeignKey("organizations.id"), nullable=False, index=True)
    check_id = Column(Integer, ForeignKey("uptime_checks.id"), nullable=False)
    ok = Column(Boolean, nullable=False)
    latency_ms = Column(Integer, nullable=True)
    status_code = Column(Integer, nullable=True)
    error = Column(String(255), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, index=True)


class StatusPage(Base):
    __tablename__ = "status_pages"

    id = Column(Integer, primary_key=True)
    organization_id = Column("org_id", String(255), ForeignKey("organizations.id"), nullable=False, unique=True)
    slug = Column(String(64), nullable=False, unique=True)
    title = Column(String(120), nullable=False)
    enabled = Column(Boolean, nullable=False, default=False, server_default=false())
    # Null means that the page stays up until someone turns it off.
    expires_at = Column(DateTime(timezone=True), nullable=True)
