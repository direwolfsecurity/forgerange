# app/routes/read/anchor_proposals.py
"""
ANCHOR LENS — READ / RUNTIME VIEW

This module provides a *lens* over anchor truth.
It MUST NOT:
- define anchor semantics
- mutate anchor meaning
- introduce new anchor fields

All anchor truth lives in:
- app/models/anchor.py
- app/routes/anchor_definitions.py
"""

from __future__ import annotations

from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import select

from app.db import get_db
from app.core.security import require_roles, require_same_org
from app.models.enums import RoleType
from app.models.anchor_award_proposal import AnchorAwardProposal
from app.models.participant import Participant
from app.schemas.read.anchor_proposals import AnchorAwardProposalOut


router = APIRouter(
    prefix="/api/read/anchor-proposals",
    tags=["read"],
)


@router.get(
    "/participants/{participant_id}",
    response_model=list[AnchorAwardProposalOut],
)
def list_anchor_proposals_for_participant(
    participant_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles(RoleType.admin, RoleType.instructor)),
):
    participant = db.get(Participant, participant_id)
    if participant is None:
        return []
    require_same_org(participant.org_id, current_user)

    rows = (
        db.execute(
            select(AnchorAwardProposal)
            .where(AnchorAwardProposal.participant_id == participant_id)
            .order_by(AnchorAwardProposal.proposed_at.asc())
        )
        .scalars()
        .all()
    )

    return [
        AnchorAwardProposalOut.model_validate(r, from_attributes=True)
        for r in rows
    ]


@router.get(
    "/{proposal_id}",
    response_model=AnchorAwardProposalOut,
)
def get_anchor_proposal(
    proposal_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles(RoleType.admin, RoleType.instructor)),
):
    row = (
        db.execute(
            select(AnchorAwardProposal)
            .where(AnchorAwardProposal.id == proposal_id)
        )
        .scalar_one_or_none()
    )

    if row is None:
        raise HTTPException(status_code=404, detail="Anchor proposal not found")

    participant = db.get(Participant, row.participant_id)
    if participant is None:
        raise HTTPException(status_code=404, detail="Participant not found")
    require_same_org(participant.org_id, current_user)

    return AnchorAwardProposalOut.model_validate(
        row, from_attributes=True
    )
