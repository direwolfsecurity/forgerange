from __future__ import annotations

from typing import Optional
from uuid import UUID
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from sqlalchemy import select

from app.db import get_db
from app.core.security import require_roles, require_same_org
from app.models.enums import RoleType
from app.models.participant import Participant
from app.models.skill import Skill
from app.models.skills_progress_state import SkillProgressState
from app.schemas.read.skills import SkillProgressOut, SkillCatalogOut


router = APIRouter(
    prefix="/api/read/skills",
    tags=["read"],
)


@router.get(
    "",
    response_model=list[SkillCatalogOut],
)
def list_skill_catalog(
    db: Session = Depends(get_db),
    q: Optional[str] = Query(
        None,
        description="Optional search over skill name/key (case-insensitive substring match).",
    ),
    _user=Depends(require_roles(RoleType.admin, RoleType.instructor)),
):
    """
    Read-only skill catalog.

    Purpose:
      - populate frontend dropdowns for authoring anchor context requirements
      - no mutation

    Gated by role (like the frameworks/dimensions read catalogs) rather than
    content:read — this is reference data, not part of the content:*
    capability migration.
    """
    query = db.query(Skill)

    if q:
        like = f"%{q.strip()}%"
        query = query.filter((Skill.name.ilike(like)) | (Skill.key.ilike(like)))

    skills = query.order_by(Skill.name.asc()).all()

    return [
        SkillCatalogOut.model_validate(s, from_attributes=True)
        for s in skills
    ]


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
