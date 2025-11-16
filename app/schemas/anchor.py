from uuid import UUID
from datetime import datetime
from pydantic import BaseModel


class AnchorBase(BaseModel):
    target_id: UUID | None = None
    name: str
    description: str | None = None
    points: int = 100
    cvss_weight: float | None = None
    mitre_technique_id: UUID | None = None
    mitre_tactic_id: str | None = None


class AnchorCreate(AnchorBase):
    pass


class AnchorUpdate(BaseModel):
    target_id: UUID | None = None
    name: str | None = None
    description: str | None = None
    points: int | None = None
    cvss_weight: float | None = None
    mitre_technique_id: UUID | None = None
    mitre_tactic_id: str | None = None


class AnchorOut(AnchorBase):
    id: UUID
    created_at: datetime

    class Config:
        from_attributes = True
