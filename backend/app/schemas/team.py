from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator

from .alert import EMAIL_PATTERN

# Each workspace has exactly one owner, so the owner role is never assigned.
AssignableRole = Literal["admin", "member"]


class InvitationCreate(BaseModel):
    email: str = Field(max_length=320)
    role: AssignableRole = "member"

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if not EMAIL_PATTERN.match(cleaned):
            raise ValueError("Enter a valid email address")
        return cleaned


class InvitationToken(BaseModel):
    token: str = Field(min_length=20, max_length=100)


class MemberRoleUpdate(BaseModel):
    role: AssignableRole


class AssigneeUpdate(BaseModel):
    user_id: Optional[int] = None
