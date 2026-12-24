import re
from typing import Optional

from pydantic import AwareDatetime, BaseModel, Field, field_validator

SLUG_PATTERN = re.compile(r"[a-z0-9](?:[a-z0-9-]*[a-z0-9])")


class UptimeCheckUpdate(BaseModel):
    url: str = Field(max_length=2048)

    @field_validator("url")
    @classmethod
    def check_url(cls, value: str) -> str:
        from app.uptime import validate_check_url

        value = value.strip()
        validate_check_url(value)
        return value


class RunbookUpdate(BaseModel):
    text: str = Field(max_length=10000)

    def cleaned(self) -> Optional[str]:
        return self.text.replace("\r\n", "\n").strip() or None


class AdaptiveUpdate(BaseModel):
    enabled: bool


class TagsUpdate(BaseModel):
    tags: list[str] = Field(max_length=10)

    @field_validator("tags")
    @classmethod
    def clean_tags(cls, value: list[str]) -> list[str]:
        cleaned = sorted({" ".join(tag.lower().split()) for tag in value} - {""})
        if any(len(tag) > 30 for tag in cleaned):
            raise ValueError("A tag can have at most 30 characters")
        return cleaned


class DependenciesUpdate(BaseModel):
    service_ids: list[int] = Field(max_length=50)


class StepUpdate(BaseModel):
    step: str = Field(min_length=1, max_length=10000)
    done: bool


class PublicService(BaseModel):
    id: int
    name: str = Field(min_length=1, max_length=120)

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Give every public service a name")
        return value.strip()


class StatusPageUpdate(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    # Left empty, the page gets an address that cannot be guessed.
    slug: Optional[str] = Field(default=None, max_length=64)
    enabled: bool
    expires_at: Optional[AwareDatetime] = None
    services: list[PublicService] = Field(max_length=100)

    @field_validator("title")
    @classmethod
    def strip_title(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Enter a title")
        return value.strip()

    @field_validator("slug")
    @classmethod
    def check_slug(cls, value: Optional[str]) -> Optional[str]:
        value = (value or "").strip().lower()
        if not value:
            return None
        if len(value) < 3 or not SLUG_PATTERN.fullmatch(value):
            raise ValueError("The address needs at least 3 characters: letters, numbers, and dashes")
        return value
