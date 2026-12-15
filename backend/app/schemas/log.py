from typing import Optional

from pydantic import BaseModel, Field, field_validator

LOG_LEVELS = {"debug", "info", "warning", "error", "critical"}


class LogEntryCreate(BaseModel):
    service_name: str = Field(min_length=1, max_length=120)
    level: str = Field(min_length=1, max_length=20)
    message: str = Field(min_length=1, max_length=4000)
    hostname: Optional[str] = Field(default=None, max_length=255)
    source: Optional[str] = Field(default=None, max_length=120)

    @field_validator("service_name", "message", "hostname", "source", mode="before")
    @classmethod
    def strip_text(cls, value):
        return value.strip() if isinstance(value, str) else value

    @field_validator("level")
    @classmethod
    def normalize_level(cls, value: str) -> str:
        normalized = value.strip().lower()
        if normalized not in LOG_LEVELS:
            raise ValueError(f"Level must be one of: {', '.join(sorted(LOG_LEVELS))}")
        return normalized

