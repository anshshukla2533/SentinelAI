"""A record of who changed roles, machines, channels, and limits. Incidents have their own timeline."""

from sqlalchemy.orm import Session

from .core.time import utcnow
from .models import AuditEvent, User


def record(db: Session, user: User, message: str) -> None:
    """The caller commits, so the entry exists only if the change does."""
    db.add(
        AuditEvent(
            organization_id=user.workspace_id,
            actor=user.email,
            message=message[:500],
            created_at=utcnow(),
        )
    )
