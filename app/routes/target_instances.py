# app/routes/target_instances.py

from __future__ import annotations

from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.db import get_db
from app.models.target_instance import TargetInstance
from app.models.participant import Participant
from app.schemas.target_instance import (
    TargetInstanceCreate,
    TargetInstanceUpdate,
    TargetInstanceOut,
)

from app.core.security import (
    require_roles,
    require_same_org,
    scoped_query,
    is_super_admin,
)
from app.models.enums import RoleType


router = APIRouter(
    prefix="/api/target-instances",
    tags=["target-instances"],
)


def _enforce_instance_org(db: Session, inst: TargetInstance, user) -> None:
    """
    A TargetInstance has no org_id of its own; its tenant derives from the
    participant it's assigned to, else the experience it belongs to. An instance
    with neither anchor has no tenant and is platform-admin-only.
    """
    if inst.participant_id:
        participant = db.get(Participant, inst.participant_id)
        if participant is not None:
            require_same_org(participant.org_id, user)
            return
    if inst.experience_id:
        from app.models.experience import Experience

        experience = db.get(Experience, inst.experience_id)
        if experience is not None:
            require_same_org(experience.org_id, user)
            return
    if not is_super_admin(user):
        raise HTTPException(status_code=404, detail="TargetInstance not found")


# ============================================================
# LIST TARGET INSTANCES
# Admin: all
# Instructor: org-scoped
# ============================================================
@router.get("/", response_model=List[TargetInstanceOut])
def list_instances(
    db: Session = Depends(get_db),
    experience_id: Optional[UUID] = Query(None),
    participant_id: Optional[UUID] = Query(None),
    template_id: Optional[UUID] = Query(None),
    state: Optional[str] = Query(None),
    current_user=Depends(require_roles(RoleType.admin, RoleType.instructor)),
):
    q = db.query(TargetInstance)

    # ---- Experience-scoped access (PRIMARY PATH) ----
    if experience_id:
        from app.models.experience import Experience

        experience = db.get(Experience, experience_id)
        if not experience:
            raise HTTPException(status_code=404, detail="Experience not found")

        # Enforce org boundary via EXPERIENCE (super_admin bypasses inside)
        require_same_org(experience.org_id, current_user)

        q = q.filter(TargetInstance.experience_id == experience_id)

    # ---- Participant-scoped access (SECONDARY PATH) ----
    if participant_id:
        participant = db.get(Participant, participant_id)
        if not participant:
            raise HTTPException(status_code=404, detail="Participant not found")

        require_same_org(participant.org_id, current_user)

        q = q.filter(TargetInstance.participant_id == participant_id)

    # ---- Other filters (safe, non-auth) ----
    if template_id:
        q = q.filter(TargetInstance.template_id == template_id)

    if state:
        q = q.filter(TargetInstance.state == state)

    from app.models.target import Target

    instances = q.order_by(TargetInstance.created_at.desc()).all()

    # Publishable inspection needs target context
    for inst in instances:
        inst.target = db.get(Target, inst.template_id)

    return instances


# ============================================================
# CREATE INSTANCE (DECLARATIVE)
# Admin: any
# Instructor: own org only
# ============================================================
@router.post("/", response_model=TargetInstanceOut, status_code=status.HTTP_201_CREATED)
def create_instance(
    payload: TargetInstanceCreate,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles(RoleType.admin, RoleType.instructor)),
):
    if payload.participant_id:
        participant = db.get(Participant, payload.participant_id)
        if not participant:
            raise HTTPException(status_code=400, detail="Unknown participant_id")

        require_same_org(participant.org_id, current_user)

    inst = TargetInstance(**payload.model_dump())
    db.add(inst)
    db.commit()
    db.refresh(inst)
    return inst


# ============================================================
# GET INSTANCE
# ============================================================
@router.get("/{instance_id}", response_model=TargetInstanceOut)
def get_instance(
    instance_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles(RoleType.admin, RoleType.instructor)),
):
    inst = db.get(TargetInstance, instance_id)
    if not inst:
        raise HTTPException(status_code=404, detail="TargetInstance not found")

    _enforce_instance_org(db, inst, current_user)

    return inst


# ============================================================
# UPDATE INSTANCE
# Admin: any
# Instructor: own org only
# ============================================================
@router.put("/{instance_id}", response_model=TargetInstanceOut)
def update_instance(
    instance_id: UUID,
    payload: TargetInstanceUpdate,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles(RoleType.admin, RoleType.instructor)),
):
    inst = db.get(TargetInstance, instance_id)
    if not inst:
        raise HTTPException(status_code=404, detail="TargetInstance not found")

    _enforce_instance_org(db, inst, current_user)

    updates = payload.model_dump(exclude_unset=True)
    for key, value in updates.items():
        setattr(inst, key, value)

    db.commit()
    db.refresh(inst)
    return inst


# ============================================================
# DELETE INSTANCE
# Admin only (V2)
# ============================================================
@router.delete("/{instance_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_instance(
    instance_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles(RoleType.admin)),
):
    inst = db.get(TargetInstance, instance_id)
    if not inst:
        raise HTTPException(status_code=404, detail="TargetInstance not found")

    _enforce_instance_org(db, inst, current_user)

    db.delete(inst)
    db.commit()
    return None
