# app/schemas/anchor_progress_summary.py

from pydantic import BaseModel
from uuid import UUID
from datetime import datetime


class AnchorProgressSummaryOut(BaseModel):
    experience_id: UUID
    participant_id: UUID

    total_anchors: int
    enabled_anchors: int
    awarded_anchors: int

    completion_percent: float

    first_awarded_at: datetime | None
    last_awarded_at: datetime | None
