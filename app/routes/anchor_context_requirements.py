# app/routes/anchor_context_requirements.py

"""
ANCHOR CONTEXT REQUIREMENT AUTHORING — WRITE SIDE (V2)

Context requirements declare the (skill, Dreyfus level) conditions under
which an anchor contributes to skill eligibility — see
app/services/skill_evaluator.py for the read-side evaluation that consumes
these rows. Authoring here does not touch runtime evaluation.

Add + delete only — no PATCH, matching the anchor_rules.py precedent (a
context requirement is a simple declarative constraint row, corrected by
delete + recreate).
"""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import text
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from app.db import get_db
from app.core.security import get_current_user, require_same_org
from app.core.policies import (
    assert_can_read_content,
    assert_can_write_content,
    assert_experience_not_locked,
    assert_anchor_not_awarded,
)
from app.models.anchor import Anchor
from app.models.anchor_context_requirement import AnchorContextRequirement
from app.models.experience import Experience
from app.models.skill import Skill
from app.schemas.anchor_context_requirement import (
    AnchorContextRequirementCreate,
    AnchorContextRequirementOut,
)

router = APIRouter(
    prefix="/api/anchors",
    tags=["Anchors"],
)


def _load_anchor_and_experience(db: Session, anchor_id: UUID):
    anchor = db.get(Anchor, anchor_id)
    if not anchor:
        raise HTTPException(status_code=404, detail="Anchor not found")

    exp = db.get(Experience, anchor.experience_id)
    if not exp:
        raise HTTPException(status_code=404, detail="Experience not found")

    return anchor, exp


def _assert_level_is_earnable(db: Session, skill_id: UUID, dreyfus_level: str) -> None:
    """
    The skill evaluator treats a (skill, level) with no skill_rules row as
    unearnable. A requirement pointing at one would never produce a skill
    assertion, so it is refused here rather than failing silently at play.
    """
    if db.get(Skill, skill_id) is None:
        raise HTTPException(status_code=404, detail="Skill not found")

    has_rule = db.execute(
        text(
            "SELECT 1 FROM forgerange.skill_rules "
            "WHERE skill_id = :s AND dreyfus_level = :lvl LIMIT 1"
        ),
        {"s": skill_id, "lvl": dreyfus_level},
    ).first()
    if has_rule is None:
        raise HTTPException(
            status_code=422,
            detail=(
                f"Skill has no rule for Dreyfus level '{dreyfus_level}', "
                "so this requirement could never be earned"
            ),
        )


# ---------------------------------------------------------
# LIST — Context requirements for an anchor
# ---------------------------------------------------------
@router.get(
    "/{anchor_id}/context-requirements",
    response_model=list[AnchorContextRequirementOut],
)
def list_anchor_context_requirements(
    anchor_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    assert_can_read_content(user=current_user, org_id=current_user.org_id)

    anchor, exp = _load_anchor_and_experience(db, anchor_id)
    require_same_org(exp.org_id, current_user)

    rows = (
        db.query(AnchorContextRequirement)
        .filter(AnchorContextRequirement.anchor_id == anchor_id)
        .order_by(AnchorContextRequirement.created_at.asc())
        .all()
    )
    return [
        AnchorContextRequirementOut.model_validate(r, from_attributes=True)
        for r in rows
    ]


# ---------------------------------------------------------
# CREATE — Add a context requirement to an anchor
# ---------------------------------------------------------
@router.post(
    "/{anchor_id}/context-requirements",
    response_model=AnchorContextRequirementOut,
    status_code=status.HTTP_201_CREATED,
)
def create_anchor_context_requirement(
    anchor_id: UUID,
    data: AnchorContextRequirementCreate,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    assert_can_write_content(user=current_user, org_id=current_user.org_id)

    anchor, exp = _load_anchor_and_experience(db, anchor_id)
    require_same_org(exp.org_id, current_user)
    assert_experience_not_locked(exp)
    assert_anchor_not_awarded(db, anchor.id)
    _assert_level_is_earnable(db, data.skill_id, data.dreyfus_level)

    requirement = AnchorContextRequirement(
        anchor_id=anchor_id,
        **data.model_dump(),
    )
    db.add(requirement)

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Context requirement already exists for this anchor/skill/dreyfus level",
        )

    db.refresh(requirement)
    return AnchorContextRequirementOut.model_validate(requirement, from_attributes=True)


# ---------------------------------------------------------
# DELETE — Remove a context requirement
# ---------------------------------------------------------
@router.delete(
    "/context-requirements/{requirement_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_anchor_context_requirement(
    requirement_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    assert_can_write_content(user=current_user, org_id=current_user.org_id)

    requirement = db.get(AnchorContextRequirement, requirement_id)
    if not requirement:
        raise HTTPException(status_code=404, detail="Context requirement not found")

    anchor, exp = _load_anchor_and_experience(db, requirement.anchor_id)
    require_same_org(exp.org_id, current_user)
    assert_experience_not_locked(exp)
    assert_anchor_not_awarded(db, anchor.id)

    db.delete(requirement)
    db.commit()
    return None
