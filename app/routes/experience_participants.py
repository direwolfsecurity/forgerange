# app/routes/experience_participants.py

from __future__ import annotations

from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.db import get_db
from app.core.security import (
    require_roles,
    require_same_org,
    is_super_admin,
)
from app.models.experience_participant import ExperienceParticipant
from app.models.experience import Experience
from app.models.participant import Participant
from app.models.enums import RoleType
from app.schemas.experience_participant import (
    ExperienceParticipantCreate,
    ExperienceParticipantUpdate,
    ExperienceParticipantOut,
)

router = APIRouter(
    prefix="/api/experience-participants",
    tags=["experience-participants"],
)


def _load_experience(db: Session, experience_id: UUID) -> Experience:
    exp = db.get(Experience, experience_id)
    if not exp:
        raise HTTPException(status_code=404, detail="Experience not found")
    return exp


def _load_participant(db: Session, participant_id: UUID) -> Participant:
    p = db.get(Participant, participant_id)
    if not p:
        raise HTTPException(status_code=404, detail="Participant not found")
    return p


@router.get("/", response_model=List[ExperienceParticipantOut])
def list_experience_participants(
    db: Session = Depends(get_db),
    experience_id: Optional[UUID] = Query(None),
    participant_id: Optional[UUID] = Query(None),
    current_user=Depends(require_roles(RoleType.admin, RoleType.instructor)),
):
    query = db.query(ExperienceParticipant).join(
        Experience, Experience.id == ExperienceParticipant.experience_id
    )

    # Org scoping via the parent experience (super_admin sees all).
    if not is_super_admin(current_user):
        query = query.filter(Experience.org_id == current_user.org_id)

    if experience_id is not None:
        query = query.filter(ExperienceParticipant.experience_id == experience_id)

    if participant_id is not None:
        query = query.filter(ExperienceParticipant.participant_id == participant_id)

    return query.order_by(ExperienceParticipant.joined_at.asc()).all()


@router.post(
    "/",
    response_model=ExperienceParticipantOut,
    status_code=status.HTTP_201_CREATED,
)
def create_experience_participant(
    payload: ExperienceParticipantCreate,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles(RoleType.admin, RoleType.instructor)),
):
    exp = _load_experience(db, payload.experience_id)
    require_same_org(exp.org_id, current_user)

    participant = _load_participant(db, payload.participant_id)
    require_same_org(participant.org_id, current_user)

    # Enrollment is a single membership per (experience, participant).
    existing = (
        db.query(ExperienceParticipant)
        .filter(
            ExperienceParticipant.experience_id == payload.experience_id,
            ExperienceParticipant.participant_id == payload.participant_id,
        )
        .first()
    )
    if existing:
        raise HTTPException(
            status_code=409,
            detail="Participant is already enrolled in this experience",
        )

    ep = ExperienceParticipant(
        experience_id=payload.experience_id,
        participant_id=payload.participant_id,
        role=payload.role,
    )
    db.add(ep)
    db.commit()
    db.refresh(ep)
    return ep


@router.get("/{enrollment_id}", response_model=ExperienceParticipantOut)
def get_experience_participant(
    enrollment_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles(RoleType.admin, RoleType.instructor)),
):
    ep = db.get(ExperienceParticipant, enrollment_id)
    if not ep:
        raise HTTPException(status_code=404, detail="Enrollment not found")

    exp = _load_experience(db, ep.experience_id)
    require_same_org(exp.org_id, current_user)
    return ep


@router.put("/{enrollment_id}", response_model=ExperienceParticipantOut)
def update_experience_participant(
    enrollment_id: UUID,
    payload: ExperienceParticipantUpdate,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles(RoleType.admin, RoleType.instructor)),
):
    ep = db.get(ExperienceParticipant, enrollment_id)
    if not ep:
        raise HTTPException(status_code=404, detail="Enrollment not found")

    exp = _load_experience(db, ep.experience_id)
    require_same_org(exp.org_id, current_user)

    data = payload.model_dump(exclude_unset=True)
    for field, value in data.items():
        setattr(ep, field, value)

    db.commit()
    db.refresh(ep)
    return ep


@router.delete("/{enrollment_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_experience_participant(
    enrollment_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles(RoleType.admin, RoleType.instructor)),
):
    ep = db.get(ExperienceParticipant, enrollment_id)
    if not ep:
        raise HTTPException(status_code=404, detail="Enrollment not found")

    exp = _load_experience(db, ep.experience_id)
    require_same_org(exp.org_id, current_user)

    db.delete(ep)
    db.commit()
    return None
