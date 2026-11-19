# app/routes/anchor_definitions.py

from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from app.models.anchor_rule import AnchorRule
from app.models.anchor_award import AnchorAward
from app.models.anchor_context_requirement import AnchorContextRequirement

from app.db import get_db
from app.core.security import (
    get_current_user,
    require_same_org,
)
from app.core.policies import (
    assert_can_read_content,
    assert_can_write_content,
    assert_experience_not_locked,
    assert_anchor_not_awarded,
    anchor_has_awards,
)
from app.models.anchor import Anchor
from app.services import anchor_play as play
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

KEY_IN_USE_MESSAGE = "Anchor key already exists for this experience"


def _anchor_out(
    anchor: Anchor, has_awards: bool, *, include_spec: bool = True
) -> AnchorAuthoringOut:
    out = AnchorAuthoringOut.model_validate(anchor, from_attributes=True)
    out.has_awards = has_awards
    # The answer key goes only to callers who can write content.
    if not include_spec:
        out.claim_spec = None
    return out


def _can_write(user) -> bool:
    try:
        assert_can_write_content(user=user, org_id=user.org_id)
        return True
    except HTTPException:
        return False


def _validated_play_fields(
    *, claim_type, claim_spec, visibility, reveal_reason
) -> dict:
    try:
        return play.validate_anchor_play_fields(
            claim_type=claim_type,
            claim_spec=claim_spec,
            visibility=visibility,
            reveal_reason=reveal_reason,
        )
    except play.ClaimSpecError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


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


    awarded_ids = set(
        db.execute(
            select(AnchorAward.anchor_id)
            .where(AnchorAward.anchor_id.in_([r.id for r in rows]))
            .distinct()
        ).scalars()
    )

    include_spec = _can_write(current_user)
    return [_anchor_out(r, r.id in awarded_ids, include_spec=include_spec) for r in rows]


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
    assert_experience_not_locked(exp)

    exists = db.execute(
        select(Anchor.id).where(
            Anchor.experience_id == data.experience_id,
            Anchor.key == data.key,
            # Retired versions keep their key but no longer hold it.
            Anchor.enabled.is_(True),
        )
    ).first()

    if exists:
        raise HTTPException(status_code=409, detail=KEY_IN_USE_MESSAGE)

    values = data.model_dump()
    values["claim_spec"] = _validated_play_fields(
        claim_type=data.claim_type,
        claim_spec=data.claim_spec,
        visibility=data.visibility,
        reveal_reason=data.reveal_reason,
    )
    anchor = Anchor(**values)
    db.add(anchor)
    db.flush()
    play.sync_claim_rule(db, anchor)
    db.commit()
    db.refresh(anchor)

    return _anchor_out(anchor, False)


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
    assert_experience_not_locked(exp)

    changes = data.model_dump(exclude_unset=True)

    # An awarded anchor is frozen, with one exception: switching it off or
    # back on. That changes whether it awards from now on, not what the
    # existing awards mean.
    has_awards = anchor_has_awards(db, anchor.id)
    if has_awards and set(changes) - {"enabled"}:
        assert_anchor_not_awarded(db, anchor.id)

    play_keys = {"claim_type", "claim_spec", "visibility", "reveal_reason"}
    if changes.keys() & play_keys:
        # Validate the anchor as it WILL be, not just the changed fields.
        # Switching claim_type without a spec, or hiding an answer anchor,
        # is refused here rather than by a database constraint.
        merged = {k: changes.get(k, getattr(anchor, k)) for k in play_keys}
        if "claim_type" in changes and "claim_spec" not in changes:
            merged["claim_spec"] = {}
        changes["claim_spec"] = _validated_play_fields(**merged)

    for k, v in changes.items():
        setattr(anchor, k, v)

    if changes.keys() & (play_keys | {"key"}):
        db.flush()
        play.sync_claim_rule(db, anchor)

    try:
        db.commit()
    except IntegrityError:
        # Re-enabling an anchor whose key a newer version now holds.
        db.rollback()
        raise HTTPException(status_code=409, detail=KEY_IN_USE_MESSAGE)

    db.refresh(anchor)
    return _anchor_out(anchor, has_awards)


@router.post(
    "/{anchor_id}/copy",
    response_model=AnchorAuthoringOut,
    status_code=201,
)
def copy_anchor_definition(
    anchor_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """
    Create the next version of an anchor. The copy takes over the key, gets
    the rules and context requirements duplicated, points back at the
    original (source_anchor_id) and is version + 1. The original is retired
    (enabled = false) in the same transaction; its awards stay attached to
    it. This is the only way to change an anchor that has awards.
    """
    assert_can_write_content(user=current_user, org_id=current_user.org_id)

    original = db.get(Anchor, anchor_id)
    if not original:
        raise HTTPException(status_code=404, detail="Anchor not found")

    exp = db.get(Experience, original.experience_id)
    if not exp:
        raise HTTPException(status_code=404, detail="Experience not found")

    require_same_org(exp.org_id, current_user)
    assert_experience_not_locked(exp)

    if not original.enabled:
        raise HTTPException(
            status_code=409,
            detail="Anchor is retired. Copy the current version instead.",
        )

    rules = list(original.rules)
    requirements = (
        db.query(AnchorContextRequirement)
        .filter(AnchorContextRequirement.anchor_id == original.id)
        .order_by(AnchorContextRequirement.created_at.asc())
        .all()
    )

    # Retire first so the key is free under the enabled-only unique index.
    original.enabled = False
    db.flush()

    copy = Anchor(
        experience_id=original.experience_id,
        key=original.key,
        name=original.name,
        description=original.description,
        enabled=True,
        framework_id=original.framework_id,
        dimension_key=original.dimension_key,
        assertion_semantics=dict(original.assertion_semantics or {}),
        prompt=original.prompt,
        visibility=original.visibility,
        reveal_reason=original.reveal_reason,
        claim_type=original.claim_type,
        claim_spec=dict(original.claim_spec or {}),
        source_anchor_id=original.id,
        version=original.version + 1,
    )
    db.add(copy)
    db.flush()

    for rule in rules:
        db.add(
            AnchorRule(
                anchor_id=copy.id,
                match_verb_iri=rule.match_verb_iri,
                match_object_iri_prefix=rule.match_object_iri_prefix,
                target_instance_id=rule.target_instance_id,
                require_target_instance_id=rule.require_target_instance_id,
            )
        )

    for req in requirements:
        db.add(
            AnchorContextRequirement(
                anchor_id=copy.id,
                skill_id=req.skill_id,
                dreyfus_level=req.dreyfus_level,
                min_instruction_scaffolding=req.min_instruction_scaffolding,
                min_environment_ambiguity=req.min_environment_ambiguity,
            )
        )

    db.commit()
    db.refresh(copy)
    return _anchor_out(copy, False)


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
    assert_experience_not_locked(exp)
    assert_anchor_not_awarded(db, anchor.id)

    # A later version points back at this one; lineage must not be broken.
    has_copies = db.execute(
        select(Anchor.id).where(Anchor.source_anchor_id == anchor.id).limit(1)
    ).first()
    if has_copies:
        raise HTTPException(
            status_code=409,
            detail="Anchor has later versions copied from it and cannot be deleted.",
        )

    db.delete(anchor)
    db.commit()
    return None
