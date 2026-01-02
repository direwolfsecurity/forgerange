# app/schemas/read/anchors.py

from pydantic import BaseModel
from uuid import UUID
from datetime import datetime
from typing import Optional
from typing import Literal



class AnchorProgressOut(BaseModel):
    anchor_id: UUID
    anchor_key: str
    anchor_name: str
    anchor_description: Optional[str]

    awarded: bool
    awarded_at: Optional[datetime]

    evidence_record_id: Optional[UUID]
    evidence_statement_timestamp: Optional[datetime]

    rule_count: int

    class Config:
        from_attributes = True
class AnchorTraceRowOut(BaseModel):
    anchor_award_id: UUID
    awarded_at: datetime

    anchor_id: UUID
    anchor_key: str
    anchor_name: str

    evidence_record_id: Optional[UUID]
    verb_iri: Optional[str]
    object_iri: Optional[str]
    statement_timestamp: Optional[datetime]
    target_instance_id: Optional[UUID]

    rule_id: Optional[UUID]
    match_verb_iri: Optional[str]
    match_object_iri_prefix: Optional[str]
    rule_target_instance_id: Optional[UUID]
    require_target_instance_id: Optional[bool]

    class Config:
        from_attributes = True


class ExperienceStateOut(BaseModel):
    experience_state: Literal[
        "not_started",
        "in_progress",
        "completed",
    ]

