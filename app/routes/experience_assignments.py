# app/routes/experience_assignments.py

from __future__ import annotations

from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.db import get_db
from app.core.security import (
    require_roles,
    require_same_org,
)
from app.models.experience_assignment import ExperienceAssignment
from app.models.experience import Experience
from app.models.enums import RoleType
from app.schemas.experience_assignment import (
    ExperienceAssignmentCreate,
    ExperienceAssignmentUpdate,
    ExperienceAssignmentOut,
)

router = APIRouter(
    prefix="/api/experience-assignments",
    tags=["experience-assignments"],
)


@router.get("/", response_model=List[ExperienceAssignmentOut])
def list_experience_assignments(
    db: Session = Depends(get_db),
    experience_id: Optional[UUID] = Query(None),
    participant_id: Optional[UUID] = Query(None),
    target_instance_id: Optional[UUID] = Query(None),
    current_user=Depends(require_roles(RoleType.admin, RoleType.instructor)),
):
    query = db.query(ExperienceAssignment)

    if experience_id is not None:
        exp = db.query(Experience).filter(Experience.id == experience_id).first()
        if not exp:
            raise HTTPException(status_code=404, detail="Experience not found")
        require_same_org(exp.org_id, current_user)
        query = query.filter(ExperienceAssignment.experience_id == experience_id)

    if participant_id is not None:
        query = query.filter(ExperienceAssignment.participant_id == participant_id)

    if target_instance_id is not None:
        query = query.filter(
            ExperienceAssignment.target_instance_id == target_instance_id
        )

    return query.order_by(ExperienceAssignment.created_at.asc()).all()


@router.post("/", response_model=ExperienceAssignmentOut, status_code=status.HTTP_201_CREATED)
def create_experience_assignment(
    payload: ExperienceAssignmentCreate,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles(RoleType.admin, RoleType.instructor)),
):
    exp = db.query(Experience).filter(Experience.id == payload.experience_id).first()
    if not exp:
        raise HTTPException(status_code=404, detail="Experience not found")

    require_same_org(exp.org_id, current_user)

    ea = ExperienceAssignment(
        experience_id=payload.experience_id,
        participant_id=payload.participant_id,
        target_instance_id=payload.target_instance_id,
        permission=payload.permission,
    )
    db.add(ea)
    db.commit()
    db.refresh(ea)
    return ea


@router.get("/{assignment_id}", response_model=ExperienceAssignmentOut)
def get_experience_assignment(
    assignment_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles(RoleType.admin, RoleType.instructor)),
):
    ea = (
        db.query(ExperienceAssignment)
        .filter(ExperienceAssignment.id == assignment_id)
        .first()
    )
    if not ea:
        raise HTTPException(status_code=404, detail="ExperienceAssignment not found")

    exp = db.query(Experience).filter(Experience.id == ea.experience_id).first()
    if not exp:
        raise HTTPException(status_code=404, detail="Experience not found")

    require_same_org(exp.org_id, current_user)
    return ea


@router.put("/{assignment_id}", response_model=ExperienceAssignmentOut)
def update_experience_assignment(
    assignment_id: UUID,
    payload: ExperienceAssignmentUpdate,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles(RoleType.admin, RoleType.instructor)),
):
    ea = (
        db.query(ExperienceAssignment)
        .filter(ExperienceAssignment.id == assignment_id)
        .first()
    )
    if not ea:
        raise HTTPException(status_code=404, detail="ExperienceAssignment not found")

    exp = db.query(Experience).filter(Experience.id == ea.experience_id).first()
    if not exp:
        raise HTTPException(status_code=404, detail="Experience not found")

    require_same_org(exp.org_id, current_user)

    data = payload.model_dump(exclude_unset=True)
    for field, value in data.items():
        setattr(ea, field, value)

    db.commit()
    db.refresh(ea)
    return ea


@router.delete("/{assignment_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_experience_assignment(
    assignment_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles(RoleType.admin, RoleType.instructor)),
):
    ea = (
        db.query(ExperienceAssignment)
        .filter(ExperienceAssignment.id == assignment_id)
        .first()
    )
    if not ea:
        raise HTTPException(status_code=404, detail="ExperienceAssignment not found")

    exp = db.query(Experience).filter(Experience.id == ea.experience_id).first()
    if not exp:
        raise HTTPException(status_code=404, detail="Experience not found")

    require_same_org(exp.org_id, current_user)

    db.delete(ea)
    db.commit()
    return None
