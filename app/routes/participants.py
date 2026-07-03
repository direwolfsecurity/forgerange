# app/routes/participants.py

from __future__ import annotations

from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.db import get_db
from app.core.security import (
    require_roles,
    require_same_org,
    scoped_query,
    is_super_admin,
)
from app.models.participant import Participant
from app.models.enums import RoleType
from app.schemas.participant import (
    ParticipantCreate,
    ParticipantUpdate,
    ParticipantOut,
)

router = APIRouter(
    prefix="/api/participants",
    tags=["participants"],
)

# ============================================================
# LIST PARTICIPANTS
# Admin: all
# Instructor: org-scoped
# ============================================================
@router.get("/", response_model=List[ParticipantOut])
def list_participants(
    db: Session = Depends(get_db),
    type: Optional[str] = Query(None),
    user_id: Optional[UUID] = Query(None),
    team_id: Optional[UUID] = Query(None),
    org_id: Optional[UUID] = Query(None),
    current_user=Depends(require_roles(RoleType.admin, RoleType.instructor)),
):
    query = scoped_query(db, Participant, current_user)

    if type is not None:
        query = query.filter(Participant.type == type)

    if user_id is not None:
        query = query.filter(Participant.user_id == user_id)

    if team_id is not None:
        query = query.filter(Participant.team_id == team_id)

    # org_id filter:
    # - super_admin may filter arbitrarily (cross-org)
    # - admin/instructor are confined to their own org by scoped_query above
    if org_id is not None:
        if not is_super_admin(current_user):
            raise HTTPException(
                status_code=403,
                detail="Only platform admins may filter by org_id",
            )
        query = query.filter(Participant.org_id == org_id)

    return query.order_by(Participant.created_at.desc()).all()


# ============================================================
# CREATE PARTICIPANT
# Admin: any org
# Instructor: forced to own org
# ============================================================
@router.post("/", response_model=ParticipantOut, status_code=status.HTTP_201_CREATED)
def create_participant(
    payload: ParticipantCreate,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles(RoleType.admin, RoleType.instructor)),
):
    # Only super_admin may create into an arbitrary org; everyone else is
    # forced to their own org.
    org_id = payload.org_id if is_super_admin(current_user) else current_user.org_id

    p = Participant(
        type=payload.type,
        user_id=payload.user_id,
        team_id=payload.team_id,
        org_id=org_id,
    )

    db.add(p)
    db.commit()
    db.refresh(p)
    return p


# ============================================================
# GET PARTICIPANT
# ============================================================
@router.get("/{participant_id}", response_model=ParticipantOut)
def get_participant(
    participant_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles(RoleType.admin, RoleType.instructor)),
):
    p = db.query(Participant).filter(Participant.id == participant_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Participant not found")

    require_same_org(p.org_id, current_user)
    return p


# ============================================================
# UPDATE PARTICIPANT
# Admin: any
# Instructor: own org only, cannot move org
# ============================================================
@router.put("/{participant_id}", response_model=ParticipantOut)
def update_participant(
    participant_id: UUID,
    payload: ParticipantUpdate,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles(RoleType.admin, RoleType.instructor)),
):
    p = db.query(Participant).filter(Participant.id == participant_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Participant not found")

    require_same_org(p.org_id, current_user)

    data = payload.model_dump(exclude_unset=True)

    # Only super_admin may move a participant across orgs
    if "org_id" in data and not is_super_admin(current_user):
        raise HTTPException(
            status_code=403,
            detail="Only platform admins may reassign participant organization",
        )

    for field, value in data.items():
        setattr(p, field, value)

    db.commit()
    db.refresh(p)
    return p


# ============================================================
# DELETE PARTICIPANT
# Admin only (V2)
# ============================================================
@router.delete("/{participant_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_participant(
    participant_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles(RoleType.admin)),
):
    p = db.query(Participant).filter(Participant.id == participant_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Participant not found")

    require_same_org(p.org_id, current_user)

    db.delete(p)
    db.commit()
    return None
