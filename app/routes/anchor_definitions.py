# app/routes/anchor_definitions.py

from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import select
from app.models.anchor_rule import AnchorRule

from app.db import get_db
from app.core.security import (
    get_current_user,
    require_same_org,
)
from app.core.policies import (
    assert_can_read_content,
    assert_can_write_content,
    assert_experience_not_operational,
)
from app.models.anchor import Anchor
from app.models.experience import Experience
from app.schemas.anchor_authoring import (
    AnchorAuthoringOut,
    AnchorAuthoringCreate,
    AnchorAuthoringUpdate,
)


router = APIRouter(
    prefix="/api/anchors",
    tags=["Anchors"],
)


@router.get(
    "/experiences/{experience_id}",
    response_model=list[AnchorAuthoringOut],
)
def list_anchors_for_experience(
    experience_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    assert_can_read_content(user=current_user, org_id=current_user.org_id)

    exp = db.get(Experience, experience_id)
    if not exp:
        return []

    require_same_org(exp.org_id, current_user)

    rows = db.execute(
        select(Anchor)
        .where(Anchor.experience_id == experience_id)
        .order_by(Anchor.created_at.asc())
    ).scalars().all()


    return [
        AnchorAuthoringOut.model_validate(r, from_attributes=True)
        for r in rows
    ]


@router.post(
    "",
    response_model=AnchorAuthoringOut,
    status_code=201,
)
def create_anchor_definition(
    data: AnchorAuthoringCreate,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    assert_can_write_content(user=current_user, org_id=current_user.org_id)

    exp = db.get(Experience, data.experience_id)
    if not exp:
        raise HTTPException(status_code=400, detail="Unknown experience_id")

    require_same_org(exp.org_id, current_user)
    assert_experience_not_operational(exp)

    exists = db.execute(
        select(Anchor.id).where(
            Anchor.experience_id == data.experience_id,
            Anchor.key == data.key,
        )
    ).first()

    if exists:
        raise HTTPException(
            status_code=409,
            detail="Anchor key already exists for this experience",
        )

    anchor = Anchor(**data.model_dump())
    db.add(anchor)
    db.commit()
    db.refresh(anchor)

    return AnchorAuthoringOut.model_validate(anchor, from_attributes=True)


@router.patch(
    "/{anchor_id}",
    response_model=AnchorAuthoringOut,
)
def update_anchor_definition(
    anchor_id: UUID,
    data: AnchorAuthoringUpdate,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    assert_can_write_content(user=current_user, org_id=current_user.org_id)

    anchor = db.get(Anchor, anchor_id)
    if not anchor:
        raise HTTPException(status_code=404, detail="Anchor not found")

    exp = db.get(Experience, anchor.experience_id)
    if not exp:
        raise HTTPException(status_code=404, detail="Experience not found")

    require_same_org(exp.org_id, current_user)
    assert_experience_not_operational(exp)

    for k, v in data.model_dump(exclude_unset=True).items():
        setattr(anchor, k, v)

    db.commit()
    db.refresh(anchor)
    return AnchorAuthoringOut.model_validate(anchor, from_attributes=True)


@router.delete(
    "/{anchor_id}",
    status_code=204,
)
def delete_anchor_definition(
    anchor_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    assert_can_write_content(user=current_user, org_id=current_user.org_id)

    anchor = db.get(Anchor, anchor_id)
    if not anchor:
        raise HTTPException(status_code=404, detail="Anchor not found")

    exp = db.get(Experience, anchor.experience_id)
    if not exp:
        raise HTTPException(status_code=404, detail="Experience not found")

    require_same_org(exp.org_id, current_user)
    assert_experience_not_operational(exp)

    db.delete(anchor)
    db.commit()
    return None
