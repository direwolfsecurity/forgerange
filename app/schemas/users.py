# app/schemas/users.py

from datetime import datetime
from uuid import UUID
from typing import Optional

from pydantic import BaseModel, EmailStr

from app.models.base_models import RoleType


# ------------------------------------------------------------
# CREATE USER
# ------------------------------------------------------------
class UserCreate(BaseModel):
    username: str
    email: Optional[EmailStr] = None
    password: str
    role: RoleType = RoleType.player
    org_id: Optional[UUID] = None
    team_id: Optional[UUID] = None


# ------------------------------------------------------------
# UPDATE USER (non-password)
# ------------------------------------------------------------
class UserUpdate(BaseModel):
    username: Optional[str] = None
    email: Optional[EmailStr] = None
    role: Optional[RoleType] = None
    org_id: Optional[UUID] = None
    team_id: Optional[UUID] = None


# ------------------------------------------------------------
# PASSWORD UPDATE ONLY
# ------------------------------------------------------------
class UserPasswordUpdate(BaseModel):
    password: str


# ------------------------------------------------------------
# OUTPUT USER
# ------------------------------------------------------------
class UserOut(BaseModel):
    id: UUID
    username: str
    email: Optional[EmailStr] = None
    role: RoleType
    org_id: Optional[UUID] = None
    team_id: Optional[UUID] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True
