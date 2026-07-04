from uuid import UUID
from datetime import datetime
from typing import Optional, List

from pydantic import BaseModel


class TargetBase(BaseModel):
    """
    Core universal target fields, aligned with the `targets` table.
    """
    name: str
    description: Optional[str] = None
    target_type: str
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    is_active: bool = True


class TargetCreate(TargetBase):
    """
    Payload for creating a target.
    Allows optional initial industry assignments.
    """
    industry_ids: Optional[List[UUID]] = None


class TargetUpdate(BaseModel):
    """
    Payload for updating a target.
    All fields optional to support partial updates.
    """
    name: Optional[str] = None
    description: Optional[str] = None
    target_type: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    is_active: Optional[bool] = None

    # Replace industries if provided
    industry_ids: Optional[List[UUID]] = None


class TargetOut(TargetBase):
    """
    Read model for targets.
    For now this includes the core fields and timestamps.
    Nested metadata (industries, services, etc.) will be added later
    as dedicated read models once the relationships are finalized.
    """
    id: UUID
    org_id: Optional[UUID] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True
