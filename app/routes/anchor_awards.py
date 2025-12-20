from __future__ import annotations

from uuid import UUID
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sqlalchemy import select

from app.db import get_db
from app.core.security import get_current_admin
from app.models.anchor_award import AnchorAward
from app.schemas.anchor_award import AnchorAwardOut


router = APIRouter(
    prefix="/api/anchors",
    tags=["Anchors"],
)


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
