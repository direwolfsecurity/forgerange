# app/routes/participants.py

from __future__ import annotations

from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.db import get_db
from app.models.participant import Participant
from app.schemas.participant import (
    ParticipantCreate,
    ParticipantUpdate,
    ParticipantOut,
)
from app.core.security import get_current_admin


router = APIRouter(
    prefix="/api/participants",
    tags=["participants"],
    dependencies=[Depends(get_current_admin)],
)


@router.get("/", response_model=List[ParticipantOut])
def list_participants(
    db: Session = Depends(get_db),
    type: Optional[str] = Query(None),
    user_id: Optional[UUID] = Query(None),
    team_id: Optional[UUID] = Query(None),
    org_id: Optional[UUID] = Query(None),
):
    query = db.query(Participant)

    if type is not None:
        query = query.filter(Participant.type == type)
    if user_id is not None:
        query = query.filter(Participant.user_id == user_id)
    if team_id is not None:
        query = query.filter(Participant.team_id == team_id)
    if org_id is not None:
        query = query.filter(Participant.org_id == org_id)

    participants = query.order_by(Participant.created_at.desc()).all()
    return participants


@router.post("/", response_model=ParticipantOut, status_code=status.HTTP_201_CREATED)
def create_participant(
    payload: ParticipantCreate,
    db: Session = Depends(get_db),
):
    p = Participant(
        type=payload.type,
        user_id=payload.user_id,
        team_id=payload.team_id,
        org_id=payload.org_id,
    )
    db.add(p)
    db.commit()
    db.refresh(p)
    return p


@router.get("/{participant_id}", response_model=ParticipantOut)
def get_participant(participant_id: UUID, db: Session = Depends(get_db)):
    p = db.query(Participant).filter(Participant.id == participant_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Participant not found")
    return p


@router.put("/{participant_id}", response_model=ParticipantOut)
def update_participant(
    participant_id: UUID,
    payload: ParticipantUpdate,
    db: Session = Depends(get_db),
):
    p = db.query(Participant).filter(Participant.id == participant_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Participant not found")

    data = payload.model_dump(exclude_unset=True)
    for field, value in data.items():
        setattr(p, field, value)

    db.commit()
    db.refresh(p)
    return p


@router.delete("/{participant_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_participant(participant_id: UUID, db: Session = Depends(get_db)):
    p = db.query(Participant).filter(Participant.id == participant_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Participant not found")
    db.delete(p)
    db.commit()
    return None

