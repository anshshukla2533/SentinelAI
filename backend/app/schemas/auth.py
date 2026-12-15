from datetime import datetime
from typing import Optional

from pydantic import BaseModel


class UserRead(BaseModel):
    id: int
    email: str
    clerk_user_id: Optional[str] = None
    default_organization_id: Optional[str] = None
    created_at: Optional[datetime] = None
