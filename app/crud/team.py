from sqlalchemy.orm import Session
from fastapi import HTTPException
from app.models.base_models import Team
from app.schemas.team import TeamCreate, TeamUpdate


def get_team(db: Session, team_id: str):
    team = db.query(Team).filter(Team.id == team_id).first()
    if not team:
        raise HTTPException(status_code=404, detail="Team not found")
    return team


def get_teams(db: Session, skip: int = 0, limit: int = 100):
    return db.query(Team).order_by(Team.created_at.desc()).offset(skip).limit(limit).all()


def create_team(db: Session, data: TeamCreate):
    db_team = Team(
        name=data.name,
        org=data.org
    )
    db.add(db_team)
    db.commit()
    db.refresh(db_team)
    return db_team


def update_team(db: Session, team_id: str, data: TeamUpdate):
    team = get_team(db, team_id)

    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(team, field, value)

    db.commit()
    db.refresh(team)
    return team


def delete_team(db: Session, team_id: str):
    team = get_team(db, team_id)
    db.delete(team)
    db.commit()
    return True
