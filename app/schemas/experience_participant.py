# app/schemas/experience_participant.py

from __future__ import annotations

from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel


class ExperienceParticipantBase(BaseModel):
    experience_id: UUID
    participant_id: UUID
    role: str = "player"


class ExperienceParticipantCreate(ExperienceParticipantBase):
    pass


class ExperienceParticipantUpdate(BaseModel):
    role: Optional[str] = None
    left_at: Optional[datetime] = None
    # Send null to clear. Validated against the experience's profile.
    assigned_perspective: Optional[str] = None
    assigned_level: Optional[str] = None


class ExperienceParticipantOut(ExperienceParticipantBase):
    id: UUID
    joined_at: datetime
    left_at: Optional[datetime] = None
    assigned_perspective: Optional[str] = None
    assigned_level: Optional[str] = None
    assigned_by: Optional[UUID] = None
    assigned_at: Optional[datetime] = None

    class Config:
        from_attributes = True
