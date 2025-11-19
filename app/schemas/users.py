from pydantic import BaseModel, EmailStr
from uuid import UUID
from datetime import datetime
from typing import Optional

# --------------------------
# OUTPUT MODEL
# --------------------------
class UserOut(BaseModel):
    id: UUID
    username: str
    email: Optional[EmailStr] = None
    role: str
    created_at: datetime
    updated_at: datetime
    team_id: Optional[UUID] = None

    class Config:
        from_attributes = True


# --------------------------
# CREATE USER (ADMIN)
# --------------------------
class UserCreate(BaseModel):
    username: str
    email: Optional[EmailStr] = None
    password: str
    role: str = "player"


# --------------------------
# UPDATE USER (ADMIN)
# --------------------------
class UserUpdate(BaseModel):
    username: str
    email: str
    role: str
    team_id: UUID | None = None
    password: str | None = None   # <-- ADD THIS

