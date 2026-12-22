import hashlib
import secrets

from fastapi import BackgroundTasks, Depends, Header, HTTPException, status
from sqlalchemy.orm import Session

from app.core.clerk import verify_clerk_token
from .core.time import as_utc, utcnow
from .database import SessionLocal
from .models import Machine, Organization, User
from .notifications import deliver_pending
from .offline import mark_recovered

# Must stay well below SENTINEL_OFFLINE_AFTER, or live machines look offline.
HEARTBEAT_WRITE_SECONDS = 10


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
    if isinstance(email, str) and email:
        return email.lower()
    return f"{clerk_user_id}@clerk.sentinel.local"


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

    organization_id = f"user_{user.id}"
    organization = db.query(Organization).filter(Organization.id == organization_id).first()

    if organization is None:
        organization = Organization(
            id=organization_id,
            name=f"{email}'s workspace",
        )
        db.add(organization)
        db.flush()

    if user.default_organization_id != organization.id:
        user.default_organization_id = organization.id

    db.commit()
    db.refresh(user)
    return user


def _user_from_clerk_token(db: Session, token: str) -> User:
    claims = verify_clerk_token(token)
    return _resolve_clerk_user(db, claims)


def get_current_user(
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> User:
    token = _extract_bearer_token(authorization)
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")

    if token.count(".") != 2:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid authentication token")

    return _user_from_clerk_token(db, token)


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

    last_seen_at = as_utc(machine.last_seen_at)
    if updated or last_seen_at is None or (now - last_seen_at).total_seconds() >= HEARTBEAT_WRITE_SECONDS:
        machine.last_seen_at = now
        updated = True

    if updated:
        db.commit()
        db.refresh(machine)

    return machine
