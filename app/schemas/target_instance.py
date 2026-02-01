from __future__ import annotations

from typing import Optional
from uuid import UUID
from datetime import datetime
from pydantic import BaseModel
from pydantic import Field

from app.schemas.target import TargetOut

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
    target: Optional[TargetOut] = None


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


class TargetInstanceOut(BaseModel):
    id: UUID
    experience_id: UUID
    template_id: UUID
    participant_id: Optional[UUID]
    state: str
    metadata_json: Optional[dict]

    target: Optional[TargetOut] = None

    class Config:
        from_attributes = True
