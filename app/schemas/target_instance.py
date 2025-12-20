from __future__ import annotations

from typing import Optional
from uuid import UUID
from datetime import datetime
from pydantic import BaseModel
from pydantic import Field


class TargetInstanceBase(BaseModel):
    template_id: UUID
    experience_id: Optional[UUID] = None
    participant_id: Optional[UUID] = None

    ip_address: Optional[str] = None
    hostname: Optional[str] = None
    infra_ref: Optional[str] = None

    state: str = "pending"
    is_persistent: bool = False
    reset_policy: str = "never"
    metadata_json: dict = Field(default_factory=dict)


class TargetInstanceCreate(TargetInstanceBase):
    pass


class TargetInstanceUpdate(BaseModel):
    ip_address: Optional[str] = None
    hostname: Optional[str] = None
    infra_ref: Optional[str] = None
    state: Optional[str] = None

    experience_id: Optional[UUID] = None
    participant_id: Optional[UUID] = None

    reset_policy: Optional[str] = None
    is_persistent: Optional[bool] = None
    metadata_json: Optional[dict] = None


class TargetInstanceOut(TargetInstanceBase):
    id: UUID
    created_at: datetime
    destroyed_at: Optional[datetime]

    class Config:
        from_attributes = True
