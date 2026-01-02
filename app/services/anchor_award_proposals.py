# app/services/anchor_award_proposals.py

from __future__ import annotations

from uuid import UUID
from typing import Iterable, Optional

from sqlalchemy.orm import Session
from sqlalchemy import select

from app.models.anchor_award_proposal import AnchorAwardProposal


VALID_RESOLUTIONS = {"auto_awarded", "ambiguous", "no_match"}


def record_anchor_award_proposal(
    db: Session,
    *,
    evidence_record_id: UUID,
    participant_id: UUID,
    candidate_anchor_ids: Iterable[UUID],
    resolution: str,
    resolved_anchor_id: Optional[UUID] = None,
) -> AnchorAwardProposal:
    """
    Write-side audit record of anchor matching outcome.

    Idempotency policy:
      - One proposal per evidence_record_id.
      - If called again for same evidence_record_id, return existing row.
        (We keep it conservative—no overwrites.)
    """

    if resolution not in VALID_RESOLUTIONS:
        raise ValueError(
            f"Invalid resolution {resolution!r}; must be one of {sorted(VALID_RESOLUTIONS)}"
        )

    existing = db.execute(
        select(AnchorAwardProposal).where(
            AnchorAwardProposal.evidence_record_id == evidence_record_id
        )
    ).scalar_one_or_none()

    if existing:
        return existing

    proposal = AnchorAwardProposal(
        evidence_record_id=evidence_record_id,
        participant_id=participant_id,
        candidate_anchor_ids=list(candidate_anchor_ids),
        resolution=resolution,
        resolved_anchor_id=resolved_anchor_id,
    )

    db.add(proposal)
    db.commit()
    db.refresh(proposal)
    return proposal
