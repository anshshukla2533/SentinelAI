from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, UniqueConstraint

from app.core.time import utcnow
from app.database.base import Base


class ApiToken(Base):
    """Lets a script read one workspace. Only a hash is stored."""

    __tablename__ = "api_tokens"

    id = Column(Integer, primary_key=True)
    organization_id = Column("org_id", String(255), ForeignKey("organizations.id"), nullable=False, index=True)
    created_by_user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    name = Column(String(120), nullable=False)
    token_hash = Column(String(64), nullable=False, unique=True)
    prefix = Column(String(20), nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)
    expires_at = Column(DateTime(timezone=True), nullable=True)
    last_used_at = Column(DateTime(timezone=True), nullable=True)


class PushSubscription(Base):
    """One browser of one person that gets alerts from one workspace."""

    __tablename__ = "push_subscriptions"
    __table_args__ = (UniqueConstraint("org_id", "endpoint_hash", name="uq_push_subscriptions_org_endpoint"),)

    id = Column(Integer, primary_key=True)
    organization_id = Column("org_id", String(255), ForeignKey("organizations.id"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    # Anyone who knows the endpoint and keys could send to this browser, so only its owner sees them.
    endpoint = Column(String(2048), nullable=False)
    endpoint_hash = Column(String(64), nullable=False)
    p256dh = Column(String(120), nullable=False)
    auth = Column(String(60), nullable=False)
    label = Column(String(120), nullable=False)
    min_severity = Column(String(20), nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)
