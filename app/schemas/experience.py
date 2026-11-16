# app/schemas/experience.py

from __future__ import annotations

from datetime import datetime
from typing import Optional, List
from uuid import UUID

from pydantic import BaseModel, Field

from app.models.enums import ExperienceMode
from app.schemas.experiences_lifecycle import ExperienceLifecycleState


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
    org_id: Optional[UUID] = None
    lifecycle_state: ExperienceLifecycleState
    created_at: datetime
    # Row last-modified time. The column is `updated_at`; the model attribute
    # is misnamed `lifecycle_updated_at`. It is bumped by any ORM update of the
    # row (onupdate=now()), not only by lifecycle transitions — the time of a
    # lifecycle change is `experience_lifecycle_transitions.occurred_at`.
    updated_at: datetime = Field(validation_alias="lifecycle_updated_at")

    # 🔑 READ FROM Experience.framework_links
    frameworks: List[ExperienceFrameworkOut] = Field(
        default_factory=list,
        validation_alias="framework_links",
    )

    class Config:
        from_attributes = True
