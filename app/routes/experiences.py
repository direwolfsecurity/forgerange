# app/routes/experiences.py

from __future__ import annotations

from typing import List, Optional
from uuid import UUID
from datetime import datetime
from sqlalchemy.orm import selectinload

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app import db
from app.db import get_db
from app.core.security import (
    require_roles,
    require_same_org,
    scoped_query,
    is_super_admin,
)
from app.models.experience import Experience
from app.models.experience_assignment import ExperienceAssignment
from app.models.participant import Participant
from app.models.target_template import TargetTemplate
from app.models.target_instance import TargetInstance
from app.models.enums import RoleType

from app.schemas.experience import (
    ExperienceCreate,
    ExperienceUpdate,
    ExperienceOut,
)
from app.schemas.experience_assignment import (
    ExperienceAssignmentOut,
)
from app.schemas.target_instance import TargetInstanceOut
from app.schemas.provisioning import (
    ProvisionRequest,
    ProvisionPlanResult,
)

from pydantic import BaseModel


router = APIRouter(
    prefix="/api/experiences",
    tags=["experiences"],
)

# ============================================================
# Experience CRUD
# ============================================================

@router.get("/", response_model=List[ExperienceOut])
def list_experiences(
    db: Session = Depends(get_db),
    mode: Optional[str] = Query(None),
    current_user=Depends(require_roles(RoleType.admin, RoleType.instructor)),
):
    query = (
        db.query(Experience)
        .options(selectinload(Experience.framework_links))
    )

    # super_admin sees all orgs; everyone else is confined to their own org.
    if not is_super_admin(current_user):
        query = query.filter(Experience.org_id == current_user.org_id)

    if mode is not None:
        query = query.filter(Experience.mode == mode)

    return query.all()


@router.post("/", response_model=ExperienceOut, status_code=status.HTTP_201_CREATED)
def create_experience(
    payload: ExperienceCreate,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles(RoleType.admin, RoleType.instructor)),
):
    exp = Experience(
        name=payload.name,
        description=payload.description,
        mode=payload.mode,
        start_time=payload.start_time,
        end_time=payload.end_time,
        org_id=current_user.org_id,
    )
    db.add(exp)
    db.commit()
    db.refresh(exp)
    return exp



@router.get("/{experience_id}", response_model=ExperienceOut)
def get_experience(
    experience_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles(RoleType.admin, RoleType.instructor)),
):
    exp = (
        db.query(Experience)
        .options(selectinload(Experience.framework_links))
        .filter(Experience.id == experience_id)
        .first()
    )
    
    if not exp:
        raise HTTPException(status_code=404, detail="Experience not found")

    require_same_org(exp.org_id, current_user)
    return exp


@router.put("/{experience_id}", response_model=ExperienceOut)
def update_experience(
    experience_id: UUID,
    payload: ExperienceUpdate,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles(RoleType.admin, RoleType.instructor)),
):
    exp = db.query(Experience).filter(Experience.id == experience_id).first()
    if not exp:
        raise HTTPException(status_code=404, detail="Experience not found")

    require_same_org(exp.org_id, current_user)

    data = payload.model_dump(exclude_unset=True)
    for field, value in data.items():
        setattr(exp, field, value)

    if payload.org_id is not None and not is_super_admin(current_user):
        raise HTTPException(
            status_code=403,
            detail="Only platform admins may reassign experience organization",
        )

    db.commit()
    db.refresh(exp)
    return exp


@router.delete("/{experience_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_experience(
    experience_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles(RoleType.admin)),
):
    exp = db.query(Experience).filter(Experience.id == experience_id).first()
    if not exp:
        raise HTTPException(status_code=404, detail="Experience not found")

    require_same_org(exp.org_id, current_user)

    db.delete(exp)
    db.commit()
    return None


# ============================================================
# Assignments — List + Bulk Create
# ============================================================

@router.get("/{experience_id}/assignments", response_model=List[ExperienceAssignmentOut])
def list_experience_assignments(
    experience_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles(RoleType.admin, RoleType.instructor)),
):
    exp = db.query(Experience).filter(Experience.id == experience_id).first()
    if not exp:
        raise HTTPException(status_code=404, detail="Experience not found")

    require_same_org(exp.org_id, current_user)

    return (
        db.query(ExperienceAssignment)
        .filter(ExperienceAssignment.experience_id == experience_id)
        .order_by(ExperienceAssignment.created_at.asc())
        .all()
    )


class BulkAssignmentItem(BaseModel):
    participant_id: UUID
    target_instance_id: UUID
    permission: str = "owner"


class BulkAssignmentRequest(BaseModel):
    assignments: List[BulkAssignmentItem]


@router.post(
    "/{experience_id}/assignments/bulk",
    response_model=List[ExperienceAssignmentOut],
    status_code=status.HTTP_201_CREATED,
)
def bulk_assign_targets_to_participants(
    experience_id: UUID,
    payload: BulkAssignmentRequest,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles(RoleType.admin, RoleType.instructor)),
):
    exp = db.query(Experience).filter(Experience.id == experience_id).first()
    if not exp:
        raise HTTPException(status_code=404, detail="Experience not found")

    require_same_org(exp.org_id, current_user)

    created: list[ExperienceAssignment] = []

    for item in payload.assignments:
        participant = (
            db.query(Participant)
            .filter(Participant.id == item.participant_id)
            .first()
        )
        if not participant:
            raise HTTPException(
                status_code=400,
                detail=f"Participant {item.participant_id} not found",
            )

        if participant.org_id != exp.org_id:
            raise HTTPException(
                status_code=400,
                detail="Participant must belong to the same organization",
            )

        ti = (
            db.query(TargetInstance)
            .filter(TargetInstance.id == item.target_instance_id)
            .first()
        )
        if not ti:
            raise HTTPException(
                status_code=400,
                detail=f"TargetInstance {item.target_instance_id} not found",
            )

        ea = ExperienceAssignment(
            experience_id=experience_id,
            participant_id=item.participant_id,
            target_instance_id=item.target_instance_id,
            permission=item.permission,
        )
        db.add(ea)
        created.append(ea)

    db.commit()
    for ea in created:
        db.refresh(ea)

    return created
