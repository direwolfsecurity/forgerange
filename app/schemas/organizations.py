# app/schemas/organizations.py

from pydantic import BaseModel, Field
from uuid import UUID
from typing import Optional, List
from datetime import datetime


# ============================================================
# Nested user output for team members
# ============================================================

class OrgUserOut(BaseModel):
    id: UUID
    username: str
    email: Optional[str] = None

    class Config:
        from_attributes = True


# ============================================================
# Nested team member output
# ============================================================

class OrgTeamMemberOut(BaseModel):
    id: UUID                 # TeamMember.id
    user: OrgUserOut         # The actual user object

    class Config:
        from_attributes = True


# ============================================================
# Nested team output for organizations
# ============================================================

class OrgTeamOut(BaseModel):
    id: UUID
    name: str
    color: Optional[str] = None

    members: List[OrgTeamMemberOut] = []

    class Config:
        from_attributes = True


# ============================================================
# Base shared fields
# ============================================================

class OrgBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = None


# ============================================================
# Create
# ============================================================

class OrgCreate(OrgBase):
    pass


# ============================================================
# Update
# ============================================================

class OrgUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    description: Optional[str] = None


# ============================================================
# Output (FINAL)
# ============================================================

class OrgOut(OrgBase):
    id: UUID
    created_at: datetime

    # NEW: expose teams + nested members + their users
    teams: List[OrgTeamOut] = []

    class Config:
        from_attributes = True
