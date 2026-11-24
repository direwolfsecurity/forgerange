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
    # Earned in an earlier session. The award stays once per participant per
    # lineage, so it is not an award of THIS session, but it is held.
    previously_earned: bool = False
    previously_earned_at: Optional[datetime] = None

    # Player-facing design (PROVISIONAL). A hidden anchor appears here only
    # once revealed (earned, or the debrief has begun) and carries the reason.
    prompt: Optional[str] = None
    claim_type: Literal["observed", "flag", "answer"] = "observed"
    visibility: Literal["listed", "hidden_until_earned", "hidden_until_debrief"] = "listed"
    reveal_reason: Optional[str] = None


class NetworkFlowOut(BaseModel):
    timestamp: datetime
    source_ip: Optional[str]
    destination_ip: Optional[str]
    destination_port: Optional[int]
    protocol: Optional[str]
    duration_s: Optional[float] = None
    bytes_orig: Optional[float] = None
    bytes_resp: Optional[float] = None


class ClaimAttemptOut(BaseModel):
    id: UUID
    created_at: datetime
    claim_type: Literal["flag", "answer"]
    value_text: str
    proof_text: Optional[str] = None
    outcome: Literal[
        "accepted", "rejected", "already_awarded", "contradiction", "rate_limited"
    ]
    reason: Optional[str] = None
    anchor_id: Optional[UUID] = None
    anchor_name: Optional[str] = None


class ContradictionNoteOut(BaseModel):
    """
    A flag submitted into this session that was issued to another. The
    student gets the message and nothing identifying; the other session and
    participant are filled in for staff only.
    """

    claim_id: UUID
    at: datetime
    message: str
    flag_owner_session_id: Optional[UUID] = None
    flag_owner_participant_id: Optional[UUID] = None


class FramingOut(BaseModel):
    """What this session actually ran at: the Dreyfus level and the deployed
    instruction level and environment complexity it resolves to, with the
    written definition of each step. A recorded fact, never a rating."""

    level: str
    instruction_level: int
    instruction_definition: str
    environment_level: int
    environment_definition: str
    perspective: str
    source: Literal["chosen", "assigned"]
    scales_version: Optional[str] = None
    profile_version: Optional[str] = None
    descriptor_hash: str

    # Staff only: who assigned it, and the exact transforms deployed (which can
    # reveal the answer, e.g. a moved port).
    assigned_by: Optional[UUID] = None
    transforms: Optional[list[dict]] = None


class SessionCompletionOut(BaseModel):
    session_id: UUID
    experience_id: UUID
    participant_id: UUID
    state: str
    started_at: Optional[datetime]
    ended_at: Optional[datetime]

    # None for a session with no recorded framing (older sessions, and
    # experiences with no difficulty profile).
    framing: Optional[FramingOut] = None

    events: list[SessionEventOut]
    timeline: list[TimelineMarkerOut]

    intent: list[IntentAnchorOut]

    response_text: Optional[str] = None
    response_captured_at: Optional[datetime] = None

    network: list[NetworkFlowOut]

    # Every attempt made in this session, awards or not.
    claims: list[ClaimAttemptOut] = []
    contradictions: list[ContradictionNoteOut] = []
