# app/routes/experience_lifecycle.py
from __future__ import annotations

from uuid import UUID, uuid4
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.db import get_db
from app.core.security import get_current_user
from app.core.policies import assert_has_capability
from app.core.lifecycle import is_adjacent_transition

from app.models import (
    Experience,
    ExperienceLifecycleTransition,
)

from app.schemas.experiences_lifecycle import (
    ExperienceLifecycleOut,
    ExperienceLifecycleTransitionsOut,
    ExperienceLifecycleTransitionCommand,
    ExperienceLifecycleTransitionOut,
    ExperienceLifecycleState,
)

router = APIRouter(prefix="/api/experiences", tags=["Experiences"])


# -------------------------------------------------------------------
# Helpers
# -------------------------------------------------------------------

def load_experience(db: Session, experience_id: UUID) -> Experience:
    exp = db.query(Experience).filter(Experience.id == experience_id).first()
    if not exp:
        raise HTTPException(status_code=404, detail="experience_not_found")
    return exp


# -------------------------------------------------------------------
# GET current lifecycle state
# -------------------------------------------------------------------

@router.get("/{experience_id}/lifecycle", response_model=ExperienceLifecycleOut)
def get_lifecycle(
    experience_id: UUID,
    db: Session = Depends(get_db),
    me=Depends(get_current_user),
):
    exp = load_experience(db, experience_id)

    # Org-scoped read (platform admin bypass happens inside resolver)
    assert_has_capability(
        user=me,
        capability="experience:read",
        org_id=exp.org_id,
    )

    return ExperienceLifecycleOut(
        experience_id=experience_id,
        current_state=ExperienceLifecycleState(exp.lifecycle_state),
        updated_at=exp.lifecycle_updated_at,
    )


# -------------------------------------------------------------------
# GET transition history
# -------------------------------------------------------------------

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
        transitions=[
            ExperienceLifecycleTransitionOut(
                experience_id=experience_id,
                transition_id=r.id,
                from_state=ExperienceLifecycleState(r.from_state),
                to_state=ExperienceLifecycleState(r.to_state),
                actor_user_id=r.actor_user_id,
                actor_org_id=r.actor_org_id,
                reason=r.reason,
                request_id=r.request_id,
                occurred_at=r.occurred_at,
                validation=None,
            )
            for r in rows
        ],
    )


# -------------------------------------------------------------------
# POST explicit lifecycle transition
# -------------------------------------------------------------------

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
    """
    Explicit, human-initiated lifecycle transition.
    """

    exp = load_experience(db, experience_id)

    # Authority: org-scoped experience author
    assert_has_capability(
        user=me,
        capability="experience:read",
        org_id=exp.org_id,
    )

    from_state = ExperienceLifecycleState(exp.lifecycle_state)

    # ------------------------------------------------------------
    # Optimistic concurrency
    # ------------------------------------------------------------
    if cmd.expected_from_state is not None:
        if cmd.expected_from_state != from_state:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "error": "state_conflict",
                    "current_state": from_state,
                    "expected_from_state": cmd.expected_from_state,
                },
            )

    # ------------------------------------------------------------
    # Adjacent-only enforcement
    # ------------------------------------------------------------
    if not is_adjacent_transition(from_state, cmd.to_state):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "error": "invalid_transition_edge",
                "from": from_state,
                "to": cmd.to_state,
            },
        )

    # ------------------------------------------------------------
    # Idempotency
    # ------------------------------------------------------------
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
            return ExperienceLifecycleTransitionOut(
                experience_id=experience_id,
                transition_id=existing.id,
                from_state=ExperienceLifecycleState(existing.from_state),
                to_state=ExperienceLifecycleState(existing.to_state),
                actor_user_id=existing.actor_user_id,
                actor_org_id=existing.actor_org_id,
                reason=existing.reason,
                request_id=existing.request_id,
                occurred_at=existing.occurred_at,
                validation=None,
            )

    # ------------------------------------------------------------
    # Validation-gated entry (read-side)
    # ------------------------------------------------------------
    # TODO: replace with real read-side validator call
    validation = {
        "can_enter": {
            cmd.to_state.value: False
        }
    }

    if not validation["can_enter"].get(cmd.to_state.value, False):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "error": "cannot_enter_state",
                "from_state": from_state,
                "to_state": cmd.to_state,
                "validation": validation,
            },
        )

    # ------------------------------------------------------------
    # Persist transition + update cached state
    # ------------------------------------------------------------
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

    return ExperienceLifecycleTransitionOut(
        experience_id=experience_id,
        transition_id=transition_id,
        from_state=from_state,
        to_state=cmd.to_state,
        actor_user_id=me.id,
        actor_org_id=exp.org_id,
        reason=cmd.reason,
        request_id=cmd.request_id,
        occurred_at=now,
        validation=validation if cmd.include_validation else None,
    )
