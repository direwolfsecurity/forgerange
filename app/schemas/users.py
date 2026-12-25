# app/schemas/users.py

from datetime import datetime
from uuid import UUID
from typing import Optional, List

from pydantic import BaseModel, EmailStr, Field

from app.models import RoleType
from app.schemas.me import MIN_PASSWORD


# ------------------------------------------------------------
# CREATE USER
# ------------------------------------------------------------
class UserCreate(BaseModel):
    username: str
    email: Optional[EmailStr] = None
    password: str

    # Legacy single-role (still supported)
    role: RoleType = RoleType.player

    # NEW: multiple platform-level roles
    platform_roles: Optional[List[str]] = None

    # Organization
    org_id: Optional[UUID] = None

    # NEW: avatar settings
    avatar_variant: Optional[str] = None
    avatar_color: Optional[str] = None



# ------------------------------------------------------------
# UPDATE USER (non-password)
# ------------------------------------------------------------
class UserUpdate(BaseModel):
    username: Optional[str] = None
    email: Optional[EmailStr] = None

    # Legacy single-role
    role: Optional[RoleType] = None

    # NEW: multiple platform roles
    platform_roles: Optional[List[str]] = None

    # Organization
    org_id: Optional[UUID] = None

    # NEW: avatar settings
    avatar_variant: Optional[str] = None
    avatar_color: Optional[str] = None



# ------------------------------------------------------------
# PASSWORD UPDATE ONLY
# ------------------------------------------------------------
class UserPasswordUpdate(BaseModel):
    password: str = Field(min_length=MIN_PASSWORD, max_length=200)

# ------------------------------------------------------------
# TEAM MINI (used in UserOut)
# ------------------------------------------------------------
class UserTeamMini(BaseModel):
    id: UUID
    name: str
    color: Optional[str] = None
    logo_url: Optional[str] = None
    org_id: Optional[UUID] = None

    class Config:
        from_attributes = True


# ------------------------------------------------------------
# OUTPUT USER
# ------------------------------------------------------------
class UserOut(BaseModel):
    id: UUID
    username: str
    email: Optional[EmailStr] = None
    role: RoleType
    org_id: Optional[UUID] = None
    created_at: datetime
    updated_at: datetime

    avatar_variant: Optional[str] = None
    avatar_color: Optional[str] = None
    # The player's own picture, if any (a /uploads/avatars/... path).
    avatar_url: Optional[str] = None

    # True until the player picks their own password (first login).
    must_change_password: bool = False

    # NEW — multiple teams via join table
    teams: list[UserTeamMini] = []

    class Config:
        from_attributes = True

