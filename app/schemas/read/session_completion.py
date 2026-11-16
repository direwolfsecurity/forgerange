# app/schemas/read/session_completion.py

from datetime import datetime
from typing import Literal, Optional
from uuid import UUID

from pydantic import BaseModel


class SessionEventOut(BaseModel):
    event_type: str
    actor_type: Optional[str]
    occurred_at: datetime
    metadata_json: Optional[dict]

    class Config:
        from_attributes = True


class TimelineMarkerOut(BaseModel):
    marker: Literal[
        "started",
        "first_traffic",
        "first_relevant_traffic",
        "last_activity",
        "marked_done",
    ]
    at: Optional[datetime]
    actor_type: Optional[str] = None


class IntentAnchorOut(BaseModel):
    anchor_id: UUID
    anchor_key: str
    anchor_name: str
    anchor_description: Optional[str]
    # Which version of the anchor this is. For an awarded anchor it is the
    # exact version that produced the award, even if a later copy has since
    # replaced it (retired = True).
    anchor_version: int = 1
    source_anchor_id: Optional[UUID] = None
    retired: bool = False
    awarded: bool
    awarded_at: Optional[datetime]


class NetworkFlowOut(BaseModel):
    timestamp: datetime
    source_ip: Optional[str]
    destination_ip: Optional[str]
    destination_port: Optional[int]
    protocol: Optional[str]
    duration_s: Optional[float] = None
    bytes_orig: Optional[float] = None
    bytes_resp: Optional[float] = None


class SessionCompletionOut(BaseModel):
    session_id: UUID
    experience_id: UUID
    participant_id: UUID
    state: str
    started_at: Optional[datetime]
    ended_at: Optional[datetime]

    events: list[SessionEventOut]
    timeline: list[TimelineMarkerOut]

    intent: list[IntentAnchorOut]

    response_text: Optional[str] = None
    response_captured_at: Optional[datetime] = None

    network: list[NetworkFlowOut]
