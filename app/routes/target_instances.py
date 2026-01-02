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
    is_admin,
)
from app.models.enums import RoleType


router = APIRouter(
    prefix="/api/target-instances",
    tags=["target-instances"],
)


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
    q = scoped_query(db, TargetInstance, current_user)

    if experience_id:
        q = q.filter(TargetInstance.experience_id == experience_id)

    if participant_id:
        q = q.join(
            Participant,
            Participant.id == TargetInstance.participant_id,
        ).filter(Participant.id == participant_id)

    if template_id:
        q = q.filter(TargetInstance.template_id == template_id)

    if state:
        q = q.filter(TargetInstance.state == state)

    return q.order_by(TargetInstance.created_at.desc()).all()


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

    if inst.participant_id:
        participant = db.get(Participant, inst.participant_id)
        require_same_org(participant.org_id, current_user)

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

    if inst.participant_id:
        participant = db.get(Participant, inst.participant_id)
        require_same_org(participant.org_id, current_user)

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

    db.delete(inst)
    db.commit()
    return None
