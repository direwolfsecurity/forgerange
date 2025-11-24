# app/routes/teams.py

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from uuid import UUID

from app.db import get_db
from app.core.security import get_current_admin
from app.models.base_models import Team, Organization
from app.schemas.teams import TeamCreate, TeamUpdate, TeamOut

router = APIRouter(tags=["Teams"])


# ============================================================
# LIST TEAMS
# ============================================================
@router.get("/", response_model=list[TeamOut])
def list_teams(
    admin=Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    return db.query(Team).order_by(Team.name.asc()).all()


# ============================================================
# CREATE TEAM  (org REQUIRED)
# ============================================================
@router.post("/", response_model=TeamOut, status_code=status.HTTP_201_CREATED)
def create_team(
    data: TeamCreate,
    admin=Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    # 1. Validate organization
    org = db.query(Organization).filter(Organization.id == data.org_id).first()
    if not org:
        raise HTTPException(status_code=400, detail="Organization not found")

    # 2. Duplicate name protection (global for now)
    if db.query(Team).filter(Team.name == data.name).first():
        raise HTTPException(status_code=400, detail="Team name already exists")

    team = Team(
        name=data.name,
        org_id=data.org_id,
    )

    db.add(team)
    db.commit()
    db.refresh(team)
    return team


# ============================================================
# GET TEAM BY ID
# ============================================================
@router.get("/{team_id}", response_model=TeamOut)
def get_team(
    team_id: UUID,
    admin=Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    team = db.query(Team).filter(Team.id == team_id).first()
    if not team:
        raise HTTPException(status_code=404, detail="Team not found")
    return team


# ============================================================
# UPDATE TEAM  (PARTIAL: name and/or org_id)
# ============================================================
@router.put("/{team_id}", response_model=TeamOut)
def update_team(
    team_id: UUID,
    data: TeamUpdate,
    admin=Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    team = db.query(Team).filter(Team.id == team_id).first()
    if not team:
        raise HTTPException(status_code=404, detail="Team not found")

    # Update name if provided
    if data.name is not None:
        team.name = data.name

    # Update org if provided
    if data.org_id is not None:
        org = db.query(Organization).filter(Organization.id == data.org_id).first()
        if not org:
            raise HTTPException(status_code=400, detail="Organization not found")
        team.org_id = data.org_id

    db.commit()
    db.refresh(team)
    return team


# ============================================================
# DELETE TEAM
# ============================================================
@router.delete("/{team_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_team(
    team_id: UUID,
    admin=Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    team = db.query(Team).filter(Team.id == team_id).first()
    if not team:
        raise HTTPException(status_code=404, detail="Team not found")

    db.delete(team)
    db.commit()
    return None
