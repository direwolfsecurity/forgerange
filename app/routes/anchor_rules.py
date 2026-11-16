# app/routes/anchor_rules.py

"""
ANCHOR RULE AUTHORING — WRITE SIDE (V2)

This module allows authors to create and delete anchor rules.

Rules:
- exist solely to make anchors measurable
- are deterministic by existence
- are NOT evaluated here
- do NOT touch runtime, awards, or evidence

Validation engine only checks:
- anchor has >= 1 rule
"""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from sqlalchemy import select

from app.db import get_db
from app.core.security import get_current_user, require_same_org
from app.core.policies import (
    assert_can_write_content,
    assert_experience_not_operational,
    assert_anchor_not_awarded,
)
from app.models.anchor import Anchor
from app.models.anchor_rule import AnchorRule
from app.models.experience import Experience
from app.schemas.anchor_rules import (
    AnchorRuleCreate,
    AnchorRuleOut,
)

router = APIRouter(
    prefix="/api/anchors",
    tags=["Anchors"],
)


# ---------------------------------------------------------
# CREATE — Add a rule to an anchor
# ---------------------------------------------------------
@router.post(
    "/{anchor_id}/rules",
    response_model=AnchorRuleOut,
    status_code=status.HTTP_201_CREATED,
)
def create_anchor_rule(
    anchor_id: UUID,
    data: AnchorRuleCreate,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    assert_can_write_content(user=current_user, org_id=current_user.org_id)

    # 1. Load anchor
    anchor = db.get(Anchor, anchor_id)
    if not anchor:
        raise HTTPException(status_code=404, detail="Anchor not found")

    # 2. Load experience for org check
    exp = db.get(Experience, anchor.experience_id)
    if not exp:
        raise HTTPException(status_code=404, detail="Experience not found")

    require_same_org(exp.org_id, current_user)
    assert_experience_not_operational(exp)
    assert_anchor_not_awarded(db, anchor.id)

    # 3. Create rule (semantics are opaque at V2)
    rule = AnchorRule(
        anchor_id=anchor_id,
        **data.model_dump(),
    )

    db.add(rule)
    db.commit()
    db.refresh(rule)

    return AnchorRuleOut.model_validate(rule, from_attributes=True)


# ---------------------------------------------------------
# DELETE — Remove a rule
# ---------------------------------------------------------
@router.delete(
    "/rules/{rule_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_anchor_rule(
    rule_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    assert_can_write_content(user=current_user, org_id=current_user.org_id)

    # 1. Load rule
    rule = db.get(AnchorRule, rule_id)
    if not rule:
        raise HTTPException(status_code=404, detail="Rule not found")

    # 2. Resolve anchor → experience for org check
    anchor = db.get(Anchor, rule.anchor_id)
    if not anchor:
        raise HTTPException(status_code=404, detail="Anchor not found")

    exp = db.get(Experience, anchor.experience_id)
    if not exp:
        raise HTTPException(status_code=404, detail="Experience not found")

    require_same_org(exp.org_id, current_user)
    assert_experience_not_operational(exp)
    assert_anchor_not_awarded(db, anchor.id)

    # 3. Delete
    db.delete(rule)
    db.commit()

    return None
