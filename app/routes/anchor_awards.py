#/ // app/routes/anchor_awards.py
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
from app.core.security import get_current_admin
from app.models.anchor_award import AnchorAward
from app.models.anchor import Anchor
from app.schemas.anchor_award import AnchorAwardOut
from app.services.skill_evaluator import evaluate_anchor_award


router = APIRouter(
    prefix="/api/anchors",
    tags=["Anchors"],
)


# ---------------------------------------------------------
# READ: existing route (unchanged)
# ---------------------------------------------------------

@router.get(
    "/participants/{participant_id}",
    response_model=list[AnchorAwardOut],
)
def list_anchor_awards_for_participant(
    participant_id: UUID,
    db: Session = Depends(get_db),
    _user=Depends(get_current_admin),
):
    rows = db.execute(
        select(AnchorAward)
        .where(AnchorAward.participant_id == participant_id)
        .order_by(AnchorAward.awarded_at.asc())
    ).scalars().all()

    return [
        AnchorAwardOut.model_validate(r, from_attributes=True)
        for r in rows
    ]


# ---------------------------------------------------------
# WRITE: explicit anchor award (NEW)
# ---------------------------------------------------------

@router.post(
    "/award",
    response_model=AnchorAwardOut,
)
def award_anchor(
    *,
    anchor_id: UUID,
    participant_id: UUID,
    evidence_record_id: UUID | None = None,
    notes: str | None = None,
    context_json: dict | None = None, 
    db: Session = Depends(get_db),
    _user=Depends(get_current_admin),
):
    """
    Explicitly award an anchor to a participant.
    Idempotent by (anchor_id, participant_id).
    """

    # Ensure anchor exists
    anchor = db.execute(
        select(Anchor).where(Anchor.id == anchor_id)
    ).scalar_one_or_none()

    if not anchor:
        raise HTTPException(status_code=404, detail="Anchor not found")

    # Check for existing award (idempotent)
    existing = db.execute(
        select(AnchorAward).where(
            AnchorAward.anchor_id == anchor_id,
            AnchorAward.participant_id == participant_id,
        )
    ).scalar_one_or_none()

    if existing:
        return AnchorAwardOut.model_validate(existing, from_attributes=True)

    # Create new award
    award = AnchorAward(
    anchor_id=anchor_id,
    participant_id=participant_id,
    evidence_record_id=evidence_record_id,
    notes=notes,
    context_json=context_json,
)


    db.add(award)
    db.commit()
    db.refresh(award)

    # 🔗 Light wiring: synchronous evaluator
    evaluate_anchor_award(award.id)

    return AnchorAwardOut.model_validate(award, from_attributes=True)
