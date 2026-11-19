# app/schemas/play_anchors.py
#
# Player-facing anchor schemas. PROVISIONAL (docs/anchor_play_slice_plan.md).
# Nothing here carries claim_spec, rules, flags or another participant's
# identity; the instructor shapes below are the only ones that do.

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

ClaimOutcome = Literal[
    "accepted", "rejected", "already_awarded", "contradiction", "rate_limited"
]


class PlayAnchorOut(BaseModel):
    anchor_id: UUID
    name: str
    prompt: str | None
    claim_type: Literal["observed", "flag", "answer"]
    # previously_earned: held from an earlier session. The award stays once
    # per participant per lineage; claims here are still recorded.
    status: Literal["open", "awarded", "previously_earned"]
    awarded_at: datetime | None = None
    # Answer anchors count per anchor; flag anchors share one per-session
    # allowance (flags are submitted without naming an anchor).
    attempts_used: int
    attempts_remaining: int
    # A hidden anchor that has been revealed, with the author's reason.
    revealed: bool = False
    reveal_reason: str | None = None


class ClaimIn(BaseModel):
    # The flag or the typed answer.
    value: str = Field(min_length=1, max_length=500)
    # Optional for flags (one general submit matches every flag of the
    # session); required for answers.
    anchor_id: UUID | None = None
    # Annotates the claim; never gates it.
    proof: str | None = Field(default=None, max_length=2000)


class ClaimOut(BaseModel):
    claim_id: UUID
    outcome: ClaimOutcome
    reason: str
    anchor_id: UUID | None = None
    anchor_name: str | None = None
    awarded: bool = False


class ClaimHistoryOut(BaseModel):
    id: UUID
    created_at: datetime
    claim_type: Literal["flag", "answer"]
    value_text: str
    proof_text: str | None
    outcome: ClaimOutcome
    reason: str | None
    anchor_id: UUID | None = None
    anchor_name: str | None = None


class SessionFlagOut(BaseModel):
    """Instructor only. Stand-in for the learner finding the flag in the VM."""

    anchor_id: UUID
    anchor_key: str
    anchor_name: str
    flag: str


class ContradictionOut(BaseModel):
    """Instructor only: whose flag was submitted into whose session."""

    claim_id: UUID
    created_at: datetime
    experience_id: UUID
    anchor_id: UUID | None
    anchor_key: str | None
    claimant_participant_id: UUID
    claimant_session_id: UUID
    flag_owner_session_id: UUID | None
    flag_owner_participant_id: UUID | None
    proof_text: str | None
