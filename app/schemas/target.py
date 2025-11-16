from uuid import UUID
from datetime import datetime
from pydantic import BaseModel, IPvAnyAddress
from typing import List

class TargetBase(BaseModel):
    hostname: str | None = None
    ip_address: IPvAnyAddress | None = None
    os: str | None = None
    cvss: float | None = None
    cve: str | None = None
    services: List[str] | None = None
    difficulty_level: int = 1
    event_id: UUID | None = None
    mitre_tactic_id: UUID | None = None
    mitre_technique_id: UUID | None = None

class TargetCreate(TargetBase):
    pass

class TargetUpdate(BaseModel):
    hostname: str | None = None
    ip_address: IPvAnyAddress | None = None
    os: str | None = None
    cvss: float | None = None
    cve: str | None = None
    services: List[str] | None = None
    difficulty_level: int | None = None
    event_id: UUID | None = None
    mitre_tactic_id: UUID | None = None
    mitre_technique_id: UUID | None = None

class TargetOut(TargetBase):
    id: UUID
    created_at: datetime

    class Config:
        from_attributes = True
