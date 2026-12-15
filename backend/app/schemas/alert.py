import re
from typing import Optional

from pydantic import BaseModel, Field, field_validator

EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class IncidentStatusUpdate(BaseModel):
    status: str = Field(min_length=1, max_length=32)


class AnalysisRequest(BaseModel):
    service_name: str = Field(min_length=1, max_length=120)
    hostname: Optional[str] = Field(default=None, max_length=255)
    window_minutes: int = Field(default=30, ge=1, le=1440)
    notification_target: Optional[str] = Field(default=None, max_length=320)

    @field_validator("service_name")
    @classmethod
    def validate_service_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Service name cannot be empty")
        return cleaned

    @field_validator("hostname")
    @classmethod
    def strip_hostname(cls, value):
        return value.strip() if isinstance(value, str) else value

    @field_validator("notification_target")
    @classmethod
    def validate_notification_target(cls, value):
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            return None
        if not EMAIL_PATTERN.match(cleaned):
            raise ValueError("Notification target must be a valid email address")
        return cleaned

