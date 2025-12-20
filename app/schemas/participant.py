# app/schemas/participant.py

from __future__ import annotations

from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel


class ParticipantBase(BaseModel):
    type: str  # "user" / "team" / "org-npc"
    user_id: Optional[UUID] = None
    team_id: Optional[UUID] = None
    org_id: Optional[UUID] = None


class ParticipantCreate(ParticipantBase):
    pass


class ParticipantUpdate(BaseModel):
    type: Optional[str] = None
    user_id: Optional[UUID] = None
    team_id: Optional[UUID] = None
    org_id: Optional[UUID] = None


class ParticipantOut(ParticipantBase):
    id: UUID
    created_at: datetime

    class Config:
        from_attributes = True
