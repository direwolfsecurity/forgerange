# app/schemas/experience.py

from __future__ import annotations

from datetime import datetime
from typing import Optional, List
from uuid import UUID

from pydantic import BaseModel, Field

from app.models.enums import ExperienceMode


class ExperienceBase(BaseModel):
    name: str
    description: Optional[str] = None
    mode: ExperienceMode
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None


class ExperienceCreate(ExperienceBase):
    pass

class ExperienceCreateAdmin(ExperienceCreate):
    org_id: UUID


class ExperienceUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    mode: Optional[ExperienceMode] = None
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None


# ----------------------------------------
# Framework link OUT (join object)
# ----------------------------------------

class ExperienceFrameworkOut(BaseModel):
    framework_id: UUID
    is_primary: bool
    notes: Optional[str] = None

    class Config:
        from_attributes = True


# ----------------------------------------
# Experience OUT
# ----------------------------------------

class ExperienceOut(ExperienceBase):
    id: UUID
    created_at: datetime

    # 🔑 READ FROM Experience.framework_links
    frameworks: List[ExperienceFrameworkOut] = Field(
        default_factory=list,
        validation_alias="framework_links",
    )

    class Config:
        from_attributes = True
