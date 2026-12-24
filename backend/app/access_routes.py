"""Routes for read-only API tokens and for alerts sent to a person's own devices."""

import hashlib
import secrets
from datetime import timedelta
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator, model_validator
from sqlalchemy import delete
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .audit import record
from .auth import API_TOKEN_PREFIX, get_current_user, get_db, hash_machine_api_key, require_admin
from .core import config
from .core.time import as_utc, utcnow
from .models import ApiToken, NotificationEvent, PushSubscription, User
from .notifications import deliver_pending, enqueue_push_test, validate_webhook_url
from .webpush import parse_receiver_keys
from .tenancy import tenant_clause

router = APIRouter()

MAX_TOKENS = 20
MAX_DEVICES = 10


# --- API tokens ---


class ApiTokenCreate(BaseModel):
    name: str = Field(max_length=120)
    # Null never expires.
    days: Optional[int] = Field(default=90, ge=1, le=365)

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Enter a name")
        return value.strip()


def _serialize_token(token: ApiToken, creator: str) -> dict:
    return {
        "id": token.id,
        "name": token.name,
        "prefix": token.prefix,
        "created_by": creator,
        "created_at": as_utc(token.created_at),
        "expires_at": as_utc(token.expires_at),
        "last_used_at": as_utc(token.last_used_at),
    }


@router.get("/api-tokens")
def list_tokens(user: User = Depends(require_admin), db: Session = Depends(get_db)):
    rows = (
        db.query(ApiToken, User.email)
        .join(User, User.id == ApiToken.created_by_user_id)
        .filter(tenant_clause(ApiToken, user))
        .order_by(ApiToken.id)
    )
    return [_serialize_token(token, email) for token, email in rows]


@router.post("/api-tokens", status_code=201)
def create_token(payload: ApiTokenCreate, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    if db.query(ApiToken).filter(tenant_clause(ApiToken, user)).count() >= MAX_TOKENS:
        raise HTTPException(status_code=409, detail=f"A workspace can have at most {MAX_TOKENS} tokens")
    secret = f"{API_TOKEN_PREFIX}{secrets.token_urlsafe(32)}"
    token = ApiToken(
        organization_id=user.workspace_id,
        created_by_user_id=user.id,
        name=payload.name,
        token_hash=hash_machine_api_key(secret),
        prefix=secret[:14],
        expires_at=utcnow() + timedelta(days=payload.days) if payload.days else None,
    )
    db.add(token)
    record(db, user, f"Created API token {token.name}")
    db.commit()
    return {**_serialize_token(token, user.email), "token": secret}


@router.delete("/api-tokens/{token_id}", status_code=204)
def revoke_token(token_id: int, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    token = db.query(ApiToken).filter(ApiToken.id == token_id, tenant_clause(ApiToken, user)).first()
    if token is None:
        raise HTTPException(status_code=404, detail="Token not found")
    record(db, user, f"Revoked API token {token.name}")
    db.delete(token)
    db.commit()


# --- Alerts on a person's own devices ---


class PushKeys(BaseModel):
    p256dh: str = Field(max_length=120)
    auth: str = Field(max_length=60)

    @model_validator(mode="after")
    def check_keys(self):
        try:
            parse_receiver_keys(self.p256dh, self.auth)
        except ValueError:
            raise ValueError("This browser sent keys that cannot be used")
        return self


class PushSubscriptionCreate(BaseModel):
    endpoint: str = Field(max_length=2048)
    keys: PushKeys
    label: str = Field(min_length=1, max_length=120)
    min_severity: Literal["warning", "critical"] = "critical"

    @field_validator("endpoint")
    @classmethod
    def check_endpoint(cls, value: str) -> str:
        validate_webhook_url("push", value)
        return value


def _serialize_device(device: PushSubscription) -> dict:
    return {
        "id": device.id,
        "endpoint": device.endpoint,
        "label": device.label,
        "min_severity": device.min_severity,
        "created_at": as_utc(device.created_at),
    }


def _own_devices(db: Session, user: User):
    return db.query(PushSubscription).filter(
        tenant_clause(PushSubscription, user), PushSubscription.user_id == user.id
    )


@router.get("/push")
def get_push_settings(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return {
        "public_key": config.VAPID_PUBLIC_KEY,
        "devices": [_serialize_device(device) for device in _own_devices(db, user).order_by(PushSubscription.id)],
    }


@router.post("/push/devices", status_code=201)
def add_device(
    payload: PushSubscriptionCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not config.VAPID_PRIVATE_KEY:
        raise HTTPException(status_code=409, detail="Push alerts are not set up on this server")
    endpoint_hash = hashlib.sha256(payload.endpoint.encode("utf-8")).hexdigest()
    # Someone else used this browser before. Their alerts must not appear here any more.
    db.execute(
        delete(PushSubscription).where(
            PushSubscription.endpoint_hash == endpoint_hash, PushSubscription.user_id != user.id
        )
    )
    device = _own_devices(db, user).filter(PushSubscription.endpoint_hash == endpoint_hash).first()
    if device is None:
        if _own_devices(db, user).count() >= MAX_DEVICES:
            raise HTTPException(status_code=409, detail=f"You can add at most {MAX_DEVICES} devices")
        device = PushSubscription(
            organization_id=user.workspace_id, user_id=user.id, endpoint=payload.endpoint, endpoint_hash=endpoint_hash
        )
        db.add(device)
    device.p256dh, device.auth = payload.keys.p256dh, payload.keys.auth
    device.label, device.min_severity = payload.label, payload.min_severity
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="This device was just added. Reload the page.")
    return _serialize_device(device)


def _device_or_404(db: Session, user: User, device_id: int) -> PushSubscription:
    device = _own_devices(db, user).filter(PushSubscription.id == device_id).first()
    if device is None:
        raise HTTPException(status_code=404, detail="Device not found")
    return device


@router.delete("/push/devices/{device_id}", status_code=204)
def remove_device(device_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.delete(_device_or_404(db, user, device_id))
    db.commit()


@router.post("/push/devices/{device_id}/test")
def test_device(device_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    key = enqueue_push_test(db, _device_or_404(db, user, device_id))
    db.commit()
    deliver_pending(key=key)
    event = db.query(NotificationEvent).filter(NotificationEvent.idempotency_key == key).populate_existing().one()
    return {"state": event.state, "error": event.error}
