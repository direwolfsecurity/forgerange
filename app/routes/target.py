# app/routes/target.py

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.db import get_db

from app.models import Target, Event
from app.schemas.target import (
    TargetOut,
    TargetCreate,
    TargetUpdate,
)
from app.core.security import get_current_user, get_current_admin


router = APIRouter(
    prefix="/api/targets",
    tags=["Targets"],
)


# =======================================================
# LIST TARGETS (ADMIN ONLY)
# =======================================================
@router.get("", response_model=list[TargetOut], dependencies=[Depends(get_current_admin)])
def list_targets(
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db),
):
    targets = (
        db.query(Target)
        .order_by(Target.created_at.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )
    return targets


# =======================================================
# GET A SINGLE TARGET (USER OR ADMIN)
# =======================================================
@router.get("/{target_id}", response_model=TargetOut)
def get_target(
    target_id: str,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    target = db.query(Target).filter(Target.id == target_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="Target not found")
    return target


# =======================================================
# CREATE TARGET (ADMIN ONLY)
# =======================================================
@router.post("", response_model=TargetOut, status_code=201, dependencies=[Depends(get_current_admin)])
def create_target(
    data: TargetCreate,
    db: Session = Depends(get_db),
):
    # Validate event association
    if data.event_id:
        event = db.query(Event).filter(Event.id == data.event_id).first()
        if not event:
            raise HTTPException(status_code=400, detail="Event not found")

    target = Target(
        hostname=data.hostname,
        ip_address=data.ip_address,
        os=data.os,
        cvss=data.cvss,
        cve=data.cve,
        services=data.services,
        difficulty_level=data.difficulty_level,
        event_id=data.event_id,
        mitre_tactic_id=data.mitre_tactic_id,
        mitre_technique_id=data.mitre_technique_id,
    )

    db.add(target)
    db.commit()
    db.refresh(target)
    return target


# =======================================================
# UPDATE TARGET (ADMIN ONLY)
# =======================================================
@router.put("/{target_id}", response_model=TargetOut, dependencies=[Depends(get_current_admin)])
def update_target(
    target_id: str,
    data: TargetUpdate,
    db: Session = Depends(get_db),
):
    target = db.query(Target).filter(Target.id == target_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="Target not found")

    # If updating event_id, validate it
    if data.event_id is not None:
        event = db.query(Event).filter(Event.id == data.event_id).first()
        if not event:
            raise HTTPException(status_code=400, detail="Event not found")

    update_data = data.dict(exclude_unset=True)
    for key, value in update_data.items():
        setattr(target, key, value)

    db.commit()
    db.refresh(target)
    return target


# =======================================================
# DELETE TARGET (ADMIN ONLY)
# =======================================================
@router.delete("/{target_id}", dependencies=[Depends(get_current_admin)])
def delete_target(
    target_id: str,
    db: Session = Depends(get_db),
):
    target = db.query(Target).filter(Target.id == target_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="Target not found")

    db.delete(target)
    db.commit()
    return {"detail": "Deleted"}
