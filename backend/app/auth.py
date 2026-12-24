import hashlib
import re
import secrets
from uuid import uuid4

from fastapi import BackgroundTasks, Depends, Header, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.clerk import verify_clerk_token
from .core.time import as_utc, utcnow
from .database import SessionLocal
from .models import ApiToken, Machine, Organization, OrganizationMember, User
from .notifications import deliver_pending
from .offline import mark_recovered

# Must stay well below SENTINEL_OFFLINE_AFTER, or live machines look offline.
HEARTBEAT_WRITE_SECONDS = 10
AGENT_VERSION_PATTERN = re.compile(r"[0-9A-Za-z.+-]{1,40}")
PLACEHOLDER_EMAIL_DOMAIN = "@clerk.sentinel.local"
API_TOKEN_PREFIX = "sk_read_"
# A token can read only this. New routes stay closed to tokens until they are added here.
API_TOKEN_ROUTES = {
    "/machines",
    "/machines/activity",
    "/services",
    "/services/{service_id}",
    "/services/{service_id}/uptime",
    "/services/{service_id}/dependencies",
    "/metrics",
    "/metrics/history",
    "/incidents",
    "/incidents/{incident_id}/context",
    "/incidents/{incident_id}/export",
    "/logs",
    "/reports",
    "/reports/{report_id}",
}


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def create_machine_api_key() -> str:
    return f"sk_machine_{secrets.token_urlsafe(32)}"


def hash_machine_api_key(api_key: str) -> str:
    return hashlib.sha256(api_key.encode("utf-8")).hexdigest()


def serialize_user(user: User) -> dict:
    return {
        "id": user.id,
        "email": user.email,
        "clerk_user_id": user.clerk_user_id,
        "default_organization_id": user.default_organization_id,
        "created_at": user.created_at,
    }


def _extract_bearer_token(authorization: str | None) -> str | None:
    scheme, _, token = (authorization or "").partition(" ")
    if scheme.lower() == "bearer" and token:
        return token
    return None


def _email_from_clerk_claims(claims: dict, clerk_user_id: str) -> str:
    email = claims.get("email") or claims.get("primary_email_address")
    # An unverified address proves nothing, and accounts and invitations are matched by email.
    if isinstance(email, str) and email and str(claims.get("email_verified")).lower() != "false":
        return email.lower()
    return f"{clerk_user_id}{PLACEHOLDER_EMAIL_DOMAIN}"


def membership_role(db: Session, user_id: int, organization_id: str) -> str | None:
    return (
        db.query(OrganizationMember.role)
        .filter(OrganizationMember.organization_id == organization_id, OrganizationMember.user_id == user_id)
        .scalar()
    )


def _ensure_default_workspace(db: Session, user: User) -> None:
    """Everyone has at least one workspace. Never re-add someone to one they left or gave away."""
    if user.default_organization_id and membership_role(db, user.id, user.default_organization_id):
        return

    memberships = (
        db.query(OrganizationMember)
        .filter(OrganizationMember.user_id == user.id)
        .order_by(OrganizationMember.id)
        .all()
    )
    memberships.sort(key=lambda item: item.role != "owner")
    if memberships:
        user.default_organization_id = memberships[0].organization_id
        return

    organization_id = f"user_{user.id}"
    if db.get(Organization, organization_id) is not None:
        organization_id = f"org_{uuid4().hex}"
    db.add(Organization(id=organization_id, name=f"{user.email}'s workspace"))
    db.flush()
    db.add(OrganizationMember(organization_id=organization_id, user_id=user.id, role="owner"))
    user.default_organization_id = organization_id


def _resolve_clerk_user(db: Session, claims: dict) -> User:
    clerk_user_id = claims.get("sub")
    if not isinstance(clerk_user_id, str) or not clerk_user_id:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid Clerk session")

    email = _email_from_clerk_claims(claims, clerk_user_id)
    user = db.query(User).filter(User.clerk_user_id == clerk_user_id).first()
    if user is None:
        user = db.query(User).filter(User.email == email).first()

    if user is None:
        user = User(
            email=email,
            clerk_user_id=clerk_user_id,
        )
        db.add(user)
        db.flush()
    elif user.clerk_user_id is None:
        user.clerk_user_id = clerk_user_id
        db.flush()
    elif (
        user.email != email
        and not email.endswith(PLACEHOLDER_EMAIL_DOMAIN)
        and db.query(User.id).filter(User.email == email).first() is None
    ):
        user.email = email

    _ensure_default_workspace(db, user)

    db.commit()
    db.refresh(user)
    return user


def _user_from_clerk_token(db: Session, token: str) -> User:
    claims = verify_clerk_token(token)
    return _resolve_clerk_user(db, claims)


def _user_from_api_token(db: Session, token: str, request: Request, workspace_id: str | None) -> User:
    """The person who created the token, limited to viewing its workspace."""
    now = utcnow()
    row = db.query(ApiToken).filter(ApiToken.token_hash == hash_machine_api_key(token)).first()
    if (
        row is None
        or (row.expires_at is not None and as_utc(row.expires_at) <= now)
        or membership_role(db, row.created_by_user_id, row.organization_id) is None
    ):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired API token")
    if request.method != "GET" or getattr(request.scope.get("route"), "path", None) not in API_TOKEN_ROUTES:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="API tokens cannot use this route")
    if workspace_id and workspace_id != row.organization_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="This token belongs to another workspace")
    organization_id, user_id = row.organization_id, row.created_by_user_id
    if row.last_used_at is None or (now - as_utc(row.last_used_at)).total_seconds() >= 60:
        row.last_used_at = now
        db.commit()
    user = db.get(User, user_id)
    user.workspace_id, user.workspace_role = organization_id, "viewer"
    return user


def get_current_user(
    request: Request,
    authorization: str | None = Header(default=None),
    x_workspace_id: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> User:
    """The signed-in user, acting in the requested workspace or in their own by default."""
    token = _extract_bearer_token(authorization)
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")

    if token.startswith(API_TOKEN_PREFIX):
        return _user_from_api_token(db, token, request, x_workspace_id)

    if token.count(".") != 2:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid authentication token")

    user = _user_from_clerk_token(db, token)
    user.workspace_id = x_workspace_id or user.default_organization_id
    user.workspace_role = membership_role(db, user.id, user.workspace_id)
    if user.workspace_role is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You do not have access to this workspace")
    return user


def require_editor(user: User = Depends(get_current_user)) -> User:
    if user.workspace_role == "viewer":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Your role can only view this workspace")
    return user


def require_admin(user: User = Depends(get_current_user)) -> User:
    if user.workspace_role not in {"owner", "admin"}:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only workspace admins can do this")
    return user


def require_owner(user: User = Depends(get_current_user)) -> User:
    if user.workspace_role != "owner":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only the workspace owner can do this")
    return user


def get_agent_user(
    x_machine_key: str | None = Header(default=None),
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> User:
    machine_key = x_machine_key or _extract_bearer_token(authorization)
    if not machine_key:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or missing agent token")

    machine = (
        db.query(Machine)
        .filter(Machine.api_key_hash == hash_machine_api_key(machine_key))
        .first()
    )
    if machine is None or machine.status == "revoked":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid machine API key")

    user = db.query(User).filter(User.id == machine.created_by_user_id).first()
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Machine owner not found")
    return user


def get_agent_machine(
    background_tasks: BackgroundTasks,
    x_machine_key: str | None = Header(default=None),
    authorization: str | None = Header(default=None),
    x_agent_version: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> Machine:
    machine_key = x_machine_key or _extract_bearer_token(authorization)
    if not machine_key:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing machine token")

    machine = (
        db.query(Machine)
        .filter(Machine.api_key_hash == hash_machine_api_key(machine_key))
        .first()
    )
    if machine is None or machine.status == "revoked":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid machine API key")

    updated = False
    now = utcnow()
    if machine.status == "pending":
        machine.status = "active"
        updated = True

    if mark_recovered(db, machine):
        background_tasks.add_task(deliver_pending)
        updated = True

    if x_agent_version and AGENT_VERSION_PATTERN.fullmatch(x_agent_version) and machine.agent_version != x_agent_version:
        machine.agent_version = x_agent_version
        updated = True

    last_seen_at = as_utc(machine.last_seen_at)
    if updated or last_seen_at is None or (now - last_seen_at).total_seconds() >= HEARTBEAT_WRITE_SECONDS:
        machine.last_seen_at = now
        updated = True

    if updated:
        db.commit()
        db.refresh(machine)

    return machine
