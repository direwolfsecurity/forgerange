# app/schemas/experience.py

from __future__ import annotations

from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel

from app.models.enums import ExperienceMode


class ExperienceBase(BaseModel):
    name: str
    description: Optional[str] = None
    mode: ExperienceMode
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None


class ExperienceCreate(ExperienceBase):
    pass


class ExperienceUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    mode: Optional[ExperienceMode] = None
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None


class ExperienceOut(ExperienceBase):
    id: UUID
    created_at: datetime

    class Config:
        from_attributes = True  # Pydantic v2 compatible
