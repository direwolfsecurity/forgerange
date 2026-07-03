# app/routes/read/experience_validation_routes.py

from uuid import UUID
from types import SimpleNamespace
from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db import get_db
from app.core.security import get_current_user, require_same_org
from app.core.capabilities import resolve_capabilities, has_capability
from app.authoring.policy import compute_authoring_policy
from app.routes.read.experience_validation import validate_experience
from app.schemas.experiences_validation import ExperienceValidationOut
from app.models.experience import Experience


router = APIRouter(
    prefix="/api/read/experiences",
    tags=["Read - Experience Validation"],
)


# -------------------------------------------------------------------
# Existing validation endpoint (unchanged)
# -------------------------------------------------------------------
@router.get(
    "/{experience_id}/validation",
    response_model=ExperienceValidationOut,
)
def get_experience_validation(
    experience_id: UUID,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    experience = db.get(Experience, experience_id)
    if experience is None:
        raise HTTPException(status_code=404, detail="Experience not found")
    require_same_org(experience.org_id, user)

    return validate_experience(db, experience_id)


# -------------------------------------------------------------------
# Authoring Policy Adapter
# -------------------------------------------------------------------
class PolicyActor:
    """
    Adapter between ForgeRange capability system and authoring policy engine.
    """
    def __init__(self, caps):
        self._caps = caps

    def has_capability(self, capability: str) -> bool:
        return has_capability(self._caps, capability)


# -------------------------------------------------------------------
# Authoring policy read endpoint
# -------------------------------------------------------------------
@router.get(
    "/{experience_id}/authoring-policy",
    response_model=Dict[str, Any],
)
def get_experience_authoring_policy(
    experience_id: UUID,
    db: Session = Depends(get_db),
    user = Depends(get_current_user),
):
    # 1. Load experience
    experience = db.get(Experience, experience_id)
    if not experience:
        raise HTTPException(status_code=404, detail="Experience not found")

    # 2. Run validation (returns dict)
    v = validate_experience(db, experience_id)

    # 3. Adapt validation dict to attribute-style object
    validation = SimpleNamespace(
        can_enter=v["can_enter"],
        blocking=v["blocking"],
        warnings=v["warnings"],
        facet_status=v["facet_status"],
    )

    # 4. Resolve capabilities in experience scope (event_id is the
    # experience's real parent event, if any — an experience does not
    # have to belong to one)
    caps = resolve_capabilities(
        user=user,
        org_id=experience.org_id,
        event_id=experience.event_id,
        experience_id=experience_id,
        team_id=None,
    )

    actor = PolicyActor(caps)

    # 5. Compute policy (pure, pytest-locked)
    return compute_authoring_policy(
        experience=experience,
        validation=validation,
        actor=actor,
    )
