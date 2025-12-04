# app/routes/team_roles.py

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.db import get_db
from app.core.security import get_current_admin
from app.models import TeamRole
from app.schemas.team_roles import (
    TeamRoleCreate,
    TeamRoleUpdate,
    TeamRoleOut,
)

router = APIRouter(
    prefix="/api/team-roles",
    tags=["team_roles"],
)



# ============================================================
# LIST TEAM ROLES
# ============================================================
@router.get("", response_model=list[TeamRoleOut])
def list_team_roles(
    admin=Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    """
    Returns all team roles.
    Admin-only.
    """
    return db.query(TeamRole).order_by(TeamRole.name.asc()).all()


# ============================================================
# CREATE TEAM ROLE
# ============================================================
@router.post("", response_model=TeamRoleOut, status_code=status.HTTP_201_CREATED)
def create_team_role(
    data: TeamRoleCreate,
    admin=Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    """
    Creates a new team-role.
    """
    existing = db.query(TeamRole).filter(TeamRole.name == data.name).first()
    if existing:
        raise HTTPException(
            status_code=400,
            detail="A team role with this name already exists",
        )

    new_role = TeamRole(
        name=data.name,
        description=data.description,
    )

    db.add(new_role)
    db.commit()
    db.refresh(new_role)
    return new_role


# ============================================================
# GET TEAM ROLE BY ID
# ============================================================
@router.get("/{role_id}", response_model=TeamRoleOut)
def get_team_role(
    role_id: int,                             # <-- FIXED
    admin=Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    role = db.query(TeamRole).filter(TeamRole.id == role_id).first()
    if not role:
        raise HTTPException(status_code=404, detail="Team role not found")
    return role


# ============================================================
# UPDATE TEAM ROLE
# ============================================================
@router.put("/{role_id}", response_model=TeamRoleOut)
def update_team_role(
    role_id: int,                             # <-- FIXED
    data: TeamRoleUpdate,
    admin=Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    role = db.query(TeamRole).filter(TeamRole.id == role_id).first()
    if not role:
        raise HTTPException(status_code=404, detail="Team role not found")

    if data.name is not None and data.name != role.name:
        if db.query(TeamRole).filter(TeamRole.name == data.name).first():
            raise HTTPException(
                status_code=400,
                detail="Another role with this name already exists",
            )
        role.name = data.name

    if data.description is not None:
        role.description = data.description

    db.commit()
    db.refresh(role)
    return role


# ============================================================
# DELETE TEAM ROLE
# ============================================================
@router.delete("/{role_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_team_role(
    role_id: int,                             # <-- FIXED
    admin=Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    role = db.query(TeamRole).filter(TeamRole.id == role_id).first()
    if not role:
        raise HTTPException(status_code=404, detail="Team role not found")

    db.delete(role)
    db.commit()
    return None
