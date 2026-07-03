from uuid import UUID
from datetime import datetime
from pydantic import BaseModel

class EventBase(BaseModel):
    name: str
    description: str | None = None
    start_time: datetime | None = None
    end_time: datetime | None = None
    phase: str | None = None
    mitre_technique_id: UUID | None = None
    mitre_tactic_id: UUID | None = None
    is_active: bool = False

class EventCreate(EventBase):
    # None → platform event (super_admin only); set → single-org event.
    org_id: UUID | None = None

class EventUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    start_time: datetime | None = None
    end_time: datetime | None = None
    phase: str | None = None
    mitre_technique_id: UUID | None = None
    mitre_tactic_id: UUID | None = None
    is_active: bool | None = None

class EventOut(EventBase):
    id: UUID
    org_id: UUID | None = None
    created_at: datetime

    class Config:
        from_attributes = True
