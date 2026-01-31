#/app/schemas/read/anchor_proposals.py
from __future__ import annotations
from datetime import datetime
from uuid import UUID
from typing import Any

from pydantic import BaseModel


class AnchorAwardProposalOut(BaseModel):
    id: UUID
    anchor_id: UUID
    participant_id: UUID
    evidence_record_id: UUID | None

    proposed_at: datetime
    rationale: str | None
    context_json: dict[str, Any] | None

    class Config:
        from_attributes = True
