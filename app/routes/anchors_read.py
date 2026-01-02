# app/routes/anchors_read.py

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sqlalchemy import select, func

from app.db import get_db
from app.core.security import (
    require_roles,
    require_same_org,
)
from app.models.anchor import Anchor
from app.models.anchor_award import AnchorAward
from app.models.experience import Experience
from app.models.participant import Participant
from app.models.enums import RoleType

from app.schemas.anchor import AnchorOut
from app.schemas.anchor_award import AnchorAwardOut
from app.schemas.anchor_progress_summary import AnchorProgressSummaryOut


router = APIRouter(
    prefix="/api/anchors",
    tags=["Anchors"],
)

# ---------------------------------------------------------
# 11.D.1 — Anchor catalog for an experience
# ---------------------------------------------------------
@router.get(
    "/experiences/{experience_id}",
    response_model=list[AnchorOut],
)
def list_anchors_for_experience(
    experience_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles(RoleType.admin, RoleType.instructor)),
):
    exp = db.get(Experience, experience_id)
    if not exp:
        return []  # consistent with prior behavior

    require_same_org(exp.org_id, current_user)

    rows = db.execute(
        select(Anchor)
        .where(Anchor.experience_id == experience_id)
        .order_by(Anchor.created_at.asc())
    ).scalars().all()

    return [
        AnchorOut.model_validate(a, from_attributes=True)
        for a in rows
    ]


# ---------------------------------------------------------
# 11.D.2 — Anchor awards for a participant (timeline)
# ---------------------------------------------------------
@router.get(
    "/participants/{participant_id}",
    response_model=list[AnchorAwardOut],
)
def list_anchor_awards_for_participant(
    participant_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles(RoleType.admin, RoleType.instructor)),
):
    participant = db.get(Participant, participant_id)
    if not participant:
        return []

    require_same_org(participant.org_id, current_user)

    rows = db.execute(
        select(AnchorAward)
        .where(AnchorAward.participant_id == participant_id)
        .order_by(AnchorAward.awarded_at.asc())
    ).scalars().all()

    return [
        AnchorAwardOut.model_validate(a, from_attributes=True)
        for a in rows
    ]


# ---------------------------------------------------------
# 11.D.3 — Progress summary (experience + participant)
# ---------------------------------------------------------
@router.get(
    "/experiences/{experience_id}/participants/{participant_id}/summary",
    response_model=AnchorProgressSummaryOut,
)
def get_anchor_progress_summary(
    experience_id: UUID,
    participant_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles(RoleType.admin, RoleType.instructor)),
):
    exp = db.get(Experience, experience_id)
    participant = db.get(Participant, participant_id)

    if not exp or not participant:
        return AnchorProgressSummaryOut(
            experience_id=experience_id,
            participant_id=participant_id,
            total_anchors=0,
            enabled_anchors=0,
            awarded_anchors=0,
            completion_percent=0.0,
            first_awarded_at=None,
            last_awarded_at=None,
        )

    require_same_org(exp.org_id, current_user)

    total_anchors = db.execute(
        select(func.count())
        .select_from(Anchor)
        .where(Anchor.experience_id == experience_id)
    ).scalar_one()

    enabled_anchors = db.execute(
        select(func.count())
        .select_from(Anchor)
        .where(
            Anchor.experience_id == experience_id,
            Anchor.enabled.is_(True),
        )
    ).scalar_one()

    awarded_q = (
        select(
            func.count(AnchorAward.id),
            func.min(AnchorAward.awarded_at),
            func.max(AnchorAward.awarded_at),
        )
        .join(Anchor, Anchor.id == AnchorAward.anchor_id)
        .where(
            Anchor.experience_id == experience_id,
            AnchorAward.participant_id == participant_id,
        )
    )

    awarded_count, first_awarded_at, last_awarded_at = db.execute(awarded_q).one()

    completion_percent = (
        (awarded_count / enabled_anchors) * 100
        if enabled_anchors > 0
        else 0.0
    )

    return AnchorProgressSummaryOut(
        experience_id=experience_id,
        participant_id=participant_id,
        total_anchors=total_anchors,
        enabled_anchors=enabled_anchors,
        awarded_anchors=awarded_count,
        completion_percent=round(completion_percent, 2),
        first_awarded_at=first_awarded_at,
        last_awarded_at=last_awarded_at,
    )
