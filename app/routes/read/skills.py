from __future__ import annotations

from uuid import UUID
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sqlalchemy import select

from app.db import get_db
from app.core.security import get_current_admin
from app.models.skills_progress_state import SkillProgressState
from app.schemas.read.skills import SkillProgressOut


router = APIRouter(
    prefix="/api/read/skills",
    tags=["read"],
)


@router.get(
    "/participants/{participant_id}",
    response_model=list[SkillProgressOut],
)
def list_skill_progress_for_participant(
    participant_id: UUID,
    db: Session = Depends(get_db),
    _admin=Depends(get_current_admin),
):
    rows = (
        db.execute(
            select(SkillProgressState)
            .where(SkillProgressState.participant_id == participant_id)
        )
        .scalars()
        .all()
    )

    return [
        SkillProgressOut.model_validate(r, from_attributes=True)
        for r in rows
    ]
