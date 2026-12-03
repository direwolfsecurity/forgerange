# app/schemas/teams.py
from uuid import UUID
from datetime import datetime
from pydantic import BaseModel, Field
from typing import Optional, List


class TeamBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    color: Optional[str] = None


class TeamCreate(TeamBase):
    # org is REQUIRED when creating a team
    org_id: UUID


class TeamUpdate(BaseModel):
    # both fields OPTIONAL for partial updates
    name: Optional[str] = None
    org_id: Optional[UUID] = None
    color: Optional[str] = None


class TeamOut(TeamBase):
    id: UUID
    org_id: Optional[UUID] = None
    created_at: datetime
    logo_url: Optional[str] = None   # ← NEW FIELD
    class_id: Optional[UUID] = None  # the team's class (migration 018)

    # NEW: team membership list (populated from team.members relationship)
    # members: List[dict] = []

    class Config:
        from_attributes = True
