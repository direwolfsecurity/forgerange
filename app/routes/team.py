from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db import get_db
from app.schemas.team import TeamOut, TeamCreate, TeamUpdate
from app.crud import team as team_crud
from app.core.security import get_current_user, get_current_admin

router = APIRouter(prefix="/teams", tags=["Teams"])


# ---------------------------------------------------
# ADMIN: list all teams
# ---------------------------------------------------
@router.get("/", response_model=list[TeamOut], dependencies=[Depends(get_current_admin)])
def list_teams(skip: int = 0, limit: int = 100, db: Session = Depends(get_db)):
    return team_crud.get_teams(db, skip, limit)


# ---------------------------------------------------
# USER OR ADMIN: view team by ID
# ---------------------------------------------------
@router.get("/{team_id}", response_model=TeamOut)
def get_team(
    team_id: str,
    db: Session = Depends(get_db),
    user=Depends(get_current_user)
):
    # any logged-in user can read any team
    return team_crud.get_team(db, team_id)


# ---------------------------------------------------
# ADMIN: create team
# ---------------------------------------------------
@router.post("/", response_model=TeamOut, status_code=201, dependencies=[Depends(get_current_admin)])
def create_team(data: TeamCreate, db: Session = Depends(get_db)):
    return team_crud.create_team(db, data)


# ---------------------------------------------------
# ADMIN: update team
# ---------------------------------------------------
@router.put("/{team_id}", response_model=TeamOut, dependencies=[Depends(get_current_admin)])
def update_team(team_id: str, data: TeamUpdate, db: Session = Depends(get_db)):
    return team_crud.update_team(db, team_id, data)


# ---------------------------------------------------
# ADMIN: delete team
# ---------------------------------------------------
@router.delete("/{team_id}", dependencies=[Depends(get_current_admin)])
def delete_team(team_id: str, db: Session = Depends(get_db)):
    team_crud.delete_team(db, team_id)
    return {"detail": "Deleted"}
