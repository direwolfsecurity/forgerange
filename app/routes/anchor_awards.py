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

from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import select

from app.db import get_db
from app.core.security import require_roles, require_same_org
from app.models.enums import RoleType
from app.models.anchor_award import AnchorAward
from app.models.anchor import Anchor
from app.models.experience import Experience
from app.models.participant import Participant
from app.schemas.anchor_award import AnchorAwardOut
from app.services.session_framing import framing_for_award
from app.services.skill_evaluator import evaluate_anchor_award


# Keys that describe how an award was earned; set by the server only.
FRAMING_KEYS = {"session_id", "level", "instruction_level", "environment_level",
                "perspective", "descriptor_hash"}

router = APIRouter(
    prefix="/api/anchors",
    tags=["Anchors"],
)


# ---------------------------------------------------------
# NOTE: GET /participants/{participant_id} (list awards for a
# participant) lives in anchors_read.py, which enforces
# require_roles(admin, instructor) + require_same_org. It used to
# be duplicated here under an admin-only, org-unscoped check; that
# copy was removed as a cross-tenant read path.
# ---------------------------------------------------------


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
    current_user=Depends(require_roles(RoleType.admin, RoleType.instructor)),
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

    # Tenant boundary: caller must share the org of both the anchor's experience
    # and the participant being awarded.
    experience = db.get(Experience, anchor.experience_id)
    if experience is None:
        raise HTTPException(status_code=404, detail="Experience not found")
    require_same_org(experience.org_id, current_user)

    participant = db.get(Participant, participant_id)
    if participant is None:
        raise HTTPException(status_code=404, detail="Participant not found")
    require_same_org(participant.org_id, current_user)

    # Check for existing award (idempotent)
    existing = db.execute(
        select(AnchorAward).where(
            AnchorAward.anchor_id == anchor_id,
            AnchorAward.participant_id == participant_id,
        )
    ).scalar_one_or_none()

    if existing:
        return AnchorAwardOut.model_validate(existing, from_attributes=True)

    # The framing is the server's to record, never the caller's: otherwise
    # anyone who may award could claim any Dreyfus level. Keep other keys the
    # caller sent, drop the framing ones, and add what the session actually ran.
    context = {k: v for k, v in (context_json or {}).items() if k not in FRAMING_KEYS}
    framing = framing_for_award(
        db,
        participant_id=participant_id,
        experience_id=anchor.experience_id,
        at=datetime.now(timezone.utc),
    )
    context.update(framing or {})

    # Create new award
    award = AnchorAward(
        anchor_id=anchor_id,
        participant_id=participant_id,
        evidence_record_id=evidence_record_id,
        notes=notes,
        context_json=context or None,
    )


    db.add(award)
    db.commit()
    db.refresh(award)

    # 🔗 Light wiring: synchronous evaluator
    evaluate_anchor_award(award.id)

    return AnchorAwardOut.model_validate(award, from_attributes=True)
