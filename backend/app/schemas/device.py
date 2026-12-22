from datetime import datetime
from uuid import UUID
from typing import Optional

from pydantic import BaseModel, Field, field_validator


def _strip_non_empty(value: str, label: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ValueError(f"{label} cannot be empty")
    return cleaned


class ServiceHealthCreate(BaseModel):
    service_name: str = Field(min_length=1, max_length=120)
    hostname: Optional[str] = Field(default=None, max_length=255)
    process_name: Optional[str] = Field(default=None, max_length=255)
    running: bool
    process_cpu: Optional[float] = Field(default=None, ge=0, le=100)
    process_memory: Optional[float] = Field(default=None, ge=0, le=100)

    @field_validator("service_name")
    @classmethod
    def validate_service_name(cls, value: str) -> str:
        return _strip_non_empty(value, "Service name")

    @field_validator("hostname", "process_name")
    @classmethod
    def strip_optional_text(cls, value):
        return value.strip() if isinstance(value, str) else value


class DeviceSummary(BaseModel):
    id: int
    name: str
    hostname: Optional[str] = None
    process_name: Optional[str] = None
    status: str
    created_at: Optional[datetime] = None
    last_seen_at: Optional[datetime] = None
    latest_metric: Optional[dict] = None
    open_incidents_count: int


class MachineCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    hostname: str = Field(min_length=1, max_length=255)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        return _strip_non_empty(value, "Machine name")

    @field_validator("hostname")
    @classmethod
    def validate_hostname(cls, value: str) -> str:
        return _strip_non_empty(value, "Hostname")


class MachineRead(BaseModel):
    id: UUID
    organization_id: str
    created_by_user_id: int
    name: str
    hostname: str
    key_prefix: str
    status: str
    connection_status: str
    offline_since: Optional[datetime] = None
    last_seen_at: Optional[datetime] = None
    created_at: Optional[datetime] = None


class MachineCreateResponse(BaseModel):
    machine: MachineRead
    machine_api_key: str

