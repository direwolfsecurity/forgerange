# app/schemas/event_team.py

from __future__ import annotations

from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel


class EventTeamCreate(BaseModel):
    team_id: UUID
    status: str = "enrolled"
    seed: Optional[int] = None
    bracket_position: Optional[int] = None


class EventTeamUpdate(BaseModel):
    status: Optional[str] = None
    seed: Optional[int] = None
    bracket_position: Optional[int] = None


class EventTeamOut(BaseModel):
    id: UUID
    event_id: UUID
    team_id: UUID
    status: str
    seed: Optional[int] = None
    bracket_position: Optional[int] = None
    joined_at: datetime

    class Config:
        from_attributes = True
