from uuid import UUID
from datetime import datetime
from pydantic import BaseModel

from app.schemas.anchor import AnchorOut


class AnchorAwardOut(BaseModel):
    id: UUID
    anchor: AnchorOut
    participant_id: UUID
    evidence_record_id: UUID | None
    awarded_at: datetime
    created_at: datetime

    class Config:
        from_attributes = True
