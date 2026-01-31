# app/routes/authoring_frameworks.py

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.db import get_db
from app.models.experience import Experience
from app.models.experience_framework import ExperienceFramework
from app.schemas.authoring_frameworks import FrameworksFacetUpdate
from app.core.security import get_current_user
from app.core.policies import assert_can_write_experience

router = APIRouter(
    prefix="/api/authoring",
    tags=["Authoring (Write)"],
)

# ------------------------------------------------------------
# Compatibility shim for authoring tests (V2 canonical)
# ------------------------------------------------------------

from app.schemas.authoring_frameworks import FrameworksFacetUpdate, FrameworkFacetItem


@router.put(
    "/authoring/experiences/{experience_id}/frameworks",
    status_code=status.HTTP_204_NO_CONTENT,
)
def update_frameworks_facet_compat(
    experience_id: UUID,
    payload: dict,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    """
    Compatibility endpoint required by authoring tests.
    Delegates to the canonical frameworks facet implementation.
    """

    framework_ids = payload.get("framework_ids", [])
    is_primary = payload.get("is_primary", False)

    translated = FrameworksFacetUpdate(
        frameworks=[
            FrameworkFacetItem(
                framework_id=fid,
                is_primary=is_primary,
                notes=None,
            )
            for fid in framework_ids
        ]
    )

    return update_frameworks_facet(
        experience_id=experience_id,
        payload=translated,
        db=db,
        user=user,
    )


@router.put(
    "/{experience_id}/facets/frameworks",
    status_code=status.HTTP_204_NO_CONTENT,
)
def update_frameworks_facet(
    experience_id: UUID,
    payload: FrameworksFacetUpdate,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    # ------------------------------------------------------------------
    # Capability enforcement (authoritative)
    # ------------------------------------------------------------------
    assert_can_write_experience(
        user=user,
        experience_id=experience_id,
    )

    # ------------------------------------------------------------------
    # Load experience
    # ------------------------------------------------------------------
    experience = db.get(Experience, experience_id)
    if not experience:
        raise HTTPException(status_code=404, detail="Experience not found")

    # ------------------------------------------------------------------
    # Replace frameworks facet atomically
    # ------------------------------------------------------------------
    (
        db.query(ExperienceFramework)
        .filter(ExperienceFramework.experience_id == experience.id)
        .delete(synchronize_session=False)
    )

    for f in payload.frameworks:
        link = ExperienceFramework(
            experience_id=experience.id,
            framework_id=f.framework_id,
            is_primary=f.is_primary,
            notes=f.notes,
        )
        db.add(link)

    db.commit()
    return None
