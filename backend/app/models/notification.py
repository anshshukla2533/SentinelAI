from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.sql import false, func

from app.database.base import Base


class NotificationChannel(Base):
    __tablename__ = "notification_channels"

    id = Column(Integer, primary_key=True)
    organization_id = Column("org_id", String(255), ForeignKey("organizations.id"), nullable=False, index=True)
    created_by_user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    type = Column(String(20), nullable=False)
    name = Column(String(120), nullable=False)
    # Webhook URLs contain credentials. Never return this value from the API.
    destination = Column(String(2048), nullable=False)
    enabled = Column(Boolean, nullable=False, default=True)
    min_severity = Column(String(20), nullable=False, default="warning")
    events = Column(String(255), nullable=False)
    daily_digest = Column(Boolean, nullable=False, default=False, server_default=false())
    last_digest_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class NotificationEvent(Base):
    """Delivery outbox. Rows are written with the incident change and sent afterwards."""

    __tablename__ = "notification_events"

    id = Column(Integer, primary_key=True)
    organization_id = Column("org_id", String(255), ForeignKey("organizations.id"), nullable=False, index=True)
    # No foreign keys: delivery history outlives deleted channels, incidents, and reports.
    channel_id = Column(Integer, nullable=True, index=True)
    push_subscription_id = Column(Integer, nullable=True)
    incident_id = Column(Integer, nullable=True, index=True)
    report_id = Column(Integer, nullable=True)
    email_target = Column(String(320), nullable=True)
    event_type = Column(String(40), nullable=False)
    idempotency_key = Column(String(120), nullable=False, unique=True)
    payload = Column(Text, nullable=False)
    state = Column(String(20), nullable=False, default="pending")
    attempts = Column(Integer, nullable=False, default=0)
    next_attempt_at = Column(DateTime(timezone=True), nullable=False)
    error = Column(String(500), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    sent_at = Column(DateTime(timezone=True), nullable=True)
