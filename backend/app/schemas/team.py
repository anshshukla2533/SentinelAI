from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator

from .alert import EMAIL_PATTERN

# Each workspace has exactly one owner. That role moves only by transferring ownership.
AssignableRole = Literal["admin", "member", "viewer"]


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


class OwnershipTransfer(BaseModel):
    user_id: int


class WorkspaceDelete(BaseModel):
    # Typed by the owner, so that nobody deletes the wrong workspace.
    name: str = Field(max_length=120)


class AssigneeUpdate(BaseModel):
    user_id: Optional[int] = None
