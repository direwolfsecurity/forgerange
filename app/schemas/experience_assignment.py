# app/schemas/experience_assignment.py

from __future__ import annotations

from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel


class ExperienceAssignmentBase(BaseModel):
    experience_id: UUID
    participant_id: UUID
    target_instance_id: UUID
    permission: str = "owner"  # "owner" / "rw" / "ro" / "attack-only" / etc.


class ExperienceAssignmentCreate(ExperienceAssignmentBase):
    pass


class ExperienceAssignmentUpdate(BaseModel):
    permission: Optional[str] = None


class ExperienceAssignmentOut(ExperienceAssignmentBase):
    id: UUID
    created_at: datetime

    class Config:
        from_attributes = True
