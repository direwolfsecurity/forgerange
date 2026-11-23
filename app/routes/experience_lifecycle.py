# app/routes/experience_lifecycle.py

from __future__ import annotations

from datetime import datetime
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.lifecycle import is_adjacent_transition
from app.core.policies import assert_has_capability
from app.core.security import get_current_user
from app.db import get_db
from app.models import Experience, ExperienceLifecycleTransition
from app.routes.read.experience_validation import validate_experience
from app.services.anchor_play import anchors_without_rules
from app.schemas.experiences_lifecycle import (
    ExperienceLifecycleOut,
    ExperienceLifecycleState,
    ExperienceLifecycleTransitionCommand,
    ExperienceLifecycleTransitionOut,
    ExperienceLifecycleTransitionsOut,
)

router = APIRouter(prefix="/api/experiences", tags=["Experiences"])


def load_experience(db: Session, experience_id: UUID) -> Experience:
    exp = db.query(Experience).filter(Experience.id == experience_id).first()

    if not exp:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="experience_not_found",
        )

    return exp


def to_lifecycle_state(value: str) -> ExperienceLifecycleState:
    return ExperienceLifecycleState(value)


def transition_to_out(
    row: ExperienceLifecycleTransition,
    *,
    validation: dict | None = None,
) -> ExperienceLifecycleTransitionOut:
    return ExperienceLifecycleTransitionOut(
        experience_id=row.experience_id,
        transition_id=row.id,
        from_state=to_lifecycle_state(row.from_state),
        to_state=to_lifecycle_state(row.to_state),
        actor_user_id=row.actor_user_id,
        actor_org_id=row.actor_org_id,
        reason=row.reason,
        request_id=row.request_id,
        occurred_at=row.occurred_at,
        validation=validation,
    )


@router.get("/{experience_id}/lifecycle", response_model=ExperienceLifecycleOut)
def get_lifecycle(
    experience_id: UUID,
    db: Session = Depends(get_db),
    me=Depends(get_current_user),
):
    exp = load_experience(db, experience_id)

    assert_has_capability(
        user=me,
        capability="experience:read",
        org_id=exp.org_id,
    )

    return ExperienceLifecycleOut(
        experience_id=experience_id,
        current_state=to_lifecycle_state(exp.lifecycle_state),
        updated_at=exp.lifecycle_updated_at,
    )


@router.get(
    "/{experience_id}/lifecycle/transitions",
    response_model=ExperienceLifecycleTransitionsOut,
)
def list_transitions(
    experience_id: UUID,
    db: Session = Depends(get_db),
    me=Depends(get_current_user),
):
    exp = load_experience(db, experience_id)

    assert_has_capability(
        user=me,
        capability="experience:read",
        org_id=exp.org_id,
    )

    rows = (
        db.query(ExperienceLifecycleTransition)
        .filter(ExperienceLifecycleTransition.experience_id == experience_id)
        .order_by(ExperienceLifecycleTransition.occurred_at.asc())
        .all()
    )

    return ExperienceLifecycleTransitionsOut(
        experience_id=experience_id,
        transitions=[transition_to_out(row) for row in rows],
    )


@router.post(
    "/{experience_id}/lifecycle/transition",
    response_model=ExperienceLifecycleTransitionOut,
    status_code=status.HTTP_200_OK,
)
def transition_lifecycle(
    experience_id: UUID,
    cmd: ExperienceLifecycleTransitionCommand,
    db: Session = Depends(get_db),
    me=Depends(get_current_user),
):
    exp = load_experience(db, experience_id)

    assert_has_capability(
        user=me,
        capability="experience:read",
        org_id=exp.org_id,
    )

    # Replay first: a retry of a request that already succeeded returns the
    # original transition, whatever state the experience has since moved to.
    if cmd.request_id is not None:
        existing = (
            db.query(ExperienceLifecycleTransition)
            .filter(
                ExperienceLifecycleTransition.experience_id == experience_id,
                ExperienceLifecycleTransition.request_id == cmd.request_id,
            )
            .first()
        )

        if existing:
            return transition_to_out(existing)

    from_state = to_lifecycle_state(exp.lifecycle_state)

    if cmd.expected_from_state is not None:
        if cmd.expected_from_state != from_state:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "error": "state_conflict",
                    "current_state": from_state.value,
                    "expected_from_state": cmd.expected_from_state.value,
                },
            )

    if not is_adjacent_transition(from_state, cmd.to_state):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "error": "invalid_transition_edge",
                "from_state": from_state.value,
                "to_state": cmd.to_state.value,
            },
        )

    validation = validate_experience(db, str(experience_id))
    can_enter = validation.get("can_enter", {})

    if cmd.to_state != ExperienceLifecycleState.draft:
        if not can_enter.get(cmd.to_state.value, False):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={
                    "error": "cannot_enter_state",
                    "from_state": from_state.value,
                    "to_state": cmd.to_state.value,
                    "validation": validation,
                },
            )

    if cmd.to_state == ExperienceLifecycleState.operational:
        bare = anchors_without_rules(db, experience_id)
        if bare:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={
                    "error": "anchors_without_rules",
                    "anchors": bare,
                    "message": "Every enabled anchor needs at least one rule "
                    "before the experience can go operational.",
                },
            )

    now = datetime.utcnow()
    transition_id = uuid4()

    row = ExperienceLifecycleTransition(
        id=transition_id,
        experience_id=experience_id,
        from_state=from_state.value,
        to_state=cmd.to_state.value,
        actor_user_id=me.id,
        actor_org_id=exp.org_id,
        reason=cmd.reason,
        request_id=cmd.request_id,
        occurred_at=now,
    )

    exp.lifecycle_state = cmd.to_state.value
    exp.lifecycle_updated_at = now

    db.add(row)
    db.add(exp)
    db.commit()
    db.refresh(row)

    return transition_to_out(
        row,
        validation=validation if cmd.include_validation else None,
    )