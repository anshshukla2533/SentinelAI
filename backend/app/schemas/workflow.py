from datetime import datetime, timedelta, timezone
from typing import Literal, Optional
from uuid import UUID

from pydantic import BaseModel, Field, field_validator, model_validator

from .alert import EMAIL_PATTERN

EventName = Literal["opened", "escalated", "acknowledged", "resolved"]
Severity = Literal["info", "warning", "critical"]


def _required_text(value: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ValueError("This field cannot be empty")
    return cleaned


class IncidentNoteCreate(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    public: bool = False

    _strip = field_validator("message")(_required_text)


class MaintenanceWindowCreate(BaseModel):
    machine_id: UUID
    service_name: Optional[str] = Field(default=None, max_length=120)
    reason: str = Field(min_length=1, max_length=255)
    starts_at: Optional[datetime] = None
    ends_at: datetime

    _strip = field_validator("reason")(_required_text)

    @field_validator("service_name")
    @classmethod
    def empty_service_is_none(cls, value):
        return (value or "").strip() or None

    @model_validator(mode="after")
    def check_times(self):
        now = datetime.now(timezone.utc)
        starts_at = self.starts_at or now
        for value in (starts_at, self.ends_at):
            if value.tzinfo is None:
                raise ValueError("Times must include a time zone")
        self.starts_at = starts_at.astimezone(timezone.utc)
        self.ends_at = self.ends_at.astimezone(timezone.utc)
        if self.ends_at <= max(self.starts_at, now):
            raise ValueError("End time must be in the future and after the start time")
        if self.ends_at - self.starts_at > timedelta(days=30):
            raise ValueError("A maintenance window can last at most 30 days")
        return self


class ChannelCreate(BaseModel):
    type: Literal["email", "webhook", "slack", "discord"]
    name: str = Field(min_length=1, max_length=120)
    destination: str = Field(min_length=1, max_length=2048)
    min_severity: Severity = "warning"
    events: list[EventName] = Field(default=["opened", "escalated", "resolved"], min_length=1)
    daily_digest: bool = False

    _strip = field_validator("name", "destination")(_required_text)

    @model_validator(mode="after")
    def check_destination(self):
        from app.notifications import validate_webhook_url

        if self.type == "email":
            if len(self.destination) > 320 or not EMAIL_PATTERN.match(self.destination):
                raise ValueError("Enter a valid email address")
        else:
            validate_webhook_url(self.type, self.destination)
        return self


class ChannelUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    enabled: Optional[bool] = None
    daily_digest: Optional[bool] = None
    min_severity: Optional[Severity] = None
    events: Optional[list[EventName]] = Field(default=None, min_length=1)
