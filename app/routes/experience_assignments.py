# app/routes/experience_assignments.py

from __future__ import annotations

from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.db import get_db
from app.models.experience_assignment import ExperienceAssignment
from app.schemas.experience_assignment import (
    ExperienceAssignmentCreate,
    ExperienceAssignmentUpdate,
    ExperienceAssignmentOut,
)
from app.core.security import get_current_admin


router = APIRouter(
    prefix="/api/experience-assignments",
    tags=["experience-assignments"],
    dependencies=[Depends(get_current_admin)],
)


@router.get("/", response_model=List[ExperienceAssignmentOut])
def list_experience_assignments(
    db: Session = Depends(get_db),
    experience_id: Optional[UUID] = Query(None),
    participant_id: Optional[UUID] = Query(None),
    target_instance_id: Optional[UUID] = Query(None),
):
    query = db.query(ExperienceAssignment)

    if experience_id is not None:
        query = query.filter(ExperienceAssignment.experience_id == experience_id)
    if participant_id is not None:
        query = query.filter(ExperienceAssignment.participant_id == participant_id)
    if target_instance_id is not None:
        query = query.filter(
            ExperienceAssignment.target_instance_id == target_instance_id
        )

    assignments = query.order_by(ExperienceAssignment.created_at.asc()).all()
    return assignments


@router.post(
    "/", response_model=ExperienceAssignmentOut, status_code=status.HTTP_201_CREATED
)
def create_experience_assignment(
    payload: ExperienceAssignmentCreate,
    db: Session = Depends(get_db),
):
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
):
    ea = (
        db.query(ExperienceAssignment)
        .filter(ExperienceAssignment.id == assignment_id)
        .first()
    )
    if not ea:
        raise HTTPException(status_code=404, detail="ExperienceAssignment not found")
    return ea


@router.put("/{assignment_id}", response_model=ExperienceAssignmentOut)
def update_experience_assignment(
    assignment_id: UUID,
    payload: ExperienceAssignmentUpdate,
    db: Session = Depends(get_db),
):
    ea = (
        db.query(ExperienceAssignment)
        .filter(ExperienceAssignment.id == assignment_id)
        .first()
    )
    if not ea:
        raise HTTPException(status_code=404, detail="ExperienceAssignment not found")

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
):
    ea = (
        db.query(ExperienceAssignment)
        .filter(ExperienceAssignment.id == assignment_id)
        .first()
    )
    if not ea:
        raise HTTPException(status_code=404, detail="ExperienceAssignment not found")
    db.delete(ea)
    db.commit()
    return None
