from __future__ import annotations

from uuid import UUID
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sqlalchemy import select

from app.db import get_db
from app.core.security import require_roles, require_same_org
from app.models.enums import RoleType
from app.models.participant import Participant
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
    current_user=Depends(require_roles(RoleType.admin, RoleType.instructor)),
):
    participant = db.get(Participant, participant_id)
    if participant is None:
        return []
    require_same_org(participant.org_id, current_user)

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
