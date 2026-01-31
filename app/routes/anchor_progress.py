# app/routes/anchor_progress.py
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

from uuid import UUID
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sqlalchemy import select, and_, outerjoin, func, case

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
from app.schemas.anchor_progress import AnchorProgressOut
from app.schemas.anchor_progress_summary import AnchorProgressSummaryOut

router = APIRouter(
    prefix="/api/progress",
    tags=["Progress"],
)


@router.get(
    "/experiences/{experience_id}/participants/{participant_id}",
    response_model=list[AnchorProgressOut],
)
def get_anchor_progress_for_participant(
    experience_id: UUID,
    participant_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles(RoleType.admin, RoleType.instructor)),
):
    exp = db.get(Experience, experience_id)
    participant = db.get(Participant, participant_id)

    if not exp or not participant:
        return []

    require_same_org(exp.org_id, current_user)

    stmt = (
        select(
            Anchor.id.label("anchor_id"),
            Anchor.key,
            Anchor.name,
            Anchor.description,
            Anchor.enabled,
            AnchorAward.awarded_at,
            AnchorAward.evidence_record_id,
        )
        .select_from(
            outerjoin(
                Anchor,
                AnchorAward,
                and_(
                    AnchorAward.anchor_id == Anchor.id,
                    AnchorAward.participant_id == participant_id,
                ),
            )
        )
        .where(Anchor.experience_id == experience_id)
        .order_by(Anchor.created_at.asc())
    )

    rows = db.execute(stmt).all()

    return [
        AnchorProgressOut(
            anchor_id=row.anchor_id,
            key=row.key,
            name=row.name,
            description=row.description,
            enabled=row.enabled,
            awarded=row.awarded_at is not None,
            awarded_at=row.awarded_at,
            evidence_record_id=row.evidence_record_id,
        )
        for row in rows
    ]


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

    stmt = (
        select(
            func.count(Anchor.id).label("total_anchors"),
            func.count(
                case((Anchor.enabled == True, 1))
            ).label("enabled_anchors"),
            func.count(
                case((AnchorAward.id != None, 1))
            ).label("awarded_anchors"),
            func.min(AnchorAward.awarded_at).label("first_awarded_at"),
            func.max(AnchorAward.awarded_at).label("last_awarded_at"),
        )
        .select_from(
            outerjoin(
                Anchor,
                AnchorAward,
                (Anchor.id == AnchorAward.anchor_id)
                & (AnchorAward.participant_id == participant_id),
            )
        )
        .where(Anchor.experience_id == experience_id)
    )

    row = db.execute(stmt).one()

    enabled = row.enabled_anchors or 0
    awarded = row.awarded_anchors or 0
    completion = (awarded / enabled) * 100 if enabled > 0 else 0.0

    return AnchorProgressSummaryOut(
        experience_id=experience_id,
        participant_id=participant_id,
        total_anchors=row.total_anchors or 0,
        enabled_anchors=enabled,
        awarded_anchors=awarded,
        completion_percent=round(completion, 2),
        first_awarded_at=row.first_awarded_at,
        last_awarded_at=row.last_awarded_at,
    )
