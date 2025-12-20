# app/routes/target_instances.py

from __future__ import annotations

from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.db import get_db
from app.models.target_instance import TargetInstance
from app.schemas.target_instance import (
    TargetInstanceCreate,
    TargetInstanceUpdate,
    TargetInstanceOut,
)

from app.core.security import get_current_admin


router = APIRouter(
    prefix="/api/target-instances",
    tags=["target-instances"],
    dependencies=[Depends(get_current_admin)],
)


# ----------------------------------------
# List all instances with filtering
# ----------------------------------------
@router.get("/", response_model=List[TargetInstanceOut])
def list_instances(
    db: Session = Depends(get_db),
    experience_id: Optional[UUID] = Query(None),
    participant_id: Optional[UUID] = Query(None),
    template_id: Optional[UUID] = Query(None),
    state: Optional[str] = Query(None),
):
    q = db.query(TargetInstance)

    if experience_id:
        q = q.filter(TargetInstance.experience_id == experience_id)
    if participant_id:
        q = q.filter(TargetInstance.participant_id == participant_id)
    if template_id:
        q = q.filter(TargetInstance.template_id == template_id)
    if state:
        q = q.filter(TargetInstance.state == state)

    return q.order_by(TargetInstance.created_at.desc()).all()


# ----------------------------------------
# Create instance (not provisioned yet)
# ----------------------------------------
@router.post("/", response_model=TargetInstanceOut, status_code=status.HTTP_201_CREATED)
def create_instance(
    payload: TargetInstanceCreate,
    db: Session = Depends(get_db),
):
    inst = TargetInstance(**payload.model_dump())
    db.add(inst)
    db.commit()
    db.refresh(inst)
    return inst


# ----------------------------------------
# Get instance
# ----------------------------------------
@router.get("/{instance_id}", response_model=TargetInstanceOut)
def get_instance(instance_id: UUID, db: Session = Depends(get_db)):
    inst = db.query(TargetInstance).filter(TargetInstance.id == instance_id).first()
    if not inst:
        raise HTTPException(status_code=404, detail="TargetInstance not found")
    return inst


# ----------------------------------------
# Update instance
# ----------------------------------------
@router.put("/{instance_id}", response_model=TargetInstanceOut)
def update_instance(
    instance_id: UUID,
    payload: TargetInstanceUpdate,
    db: Session = Depends(get_db),
):
    inst = db.query(TargetInstance).filter(TargetInstance.id == instance_id).first()
    if not inst:
        raise HTTPException(status_code=404, detail="TargetInstance not found")

    updates = payload.model_dump(exclude_unset=True)
    for key, value in updates.items():
        setattr(inst, key, value)

    db.commit()
    db.refresh(inst)
    return inst


# ----------------------------------------
# Delete instance
# ----------------------------------------
@router.delete("/{instance_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_instance(instance_id: UUID, db: Session = Depends(get_db)):
    inst = db.query(TargetInstance).filter(TargetInstance.id == instance_id).first()
    if not inst:
        raise HTTPException(status_code=404, detail="TargetInstance not found")

    db.delete(inst)
    db.commit()
    return None
