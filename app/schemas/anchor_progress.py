# app/schemas/anchor_progress.py

from uuid import UUID
from datetime import datetime
from pydantic import BaseModel


class AnchorProgressOut(BaseModel):
    anchor_id: UUID
    key: str
    name: str
    description: str | None
    enabled: bool

    awarded: bool
    awarded_at: datetime | None = None
    evidence_record_id: UUID | None = None

    class Config:
        from_attributes = True
