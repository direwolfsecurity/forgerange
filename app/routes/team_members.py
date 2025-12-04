# app/routes/team_members.py

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session, joinedload
from uuid import UUID

from app.db import get_db
from app.core.security import get_current_admin
from app.models import Team, User, TeamMember, TeamRole
from app.schemas.team_members import (
    TeamMemberCreate,
    TeamMemberUpdate,
    TeamMemberOut,
)
router = APIRouter(
    prefix="/api/teams",
    tags=["Team Members"],
)



# ============================================================
# LIST TEAM MEMBERS
# /teams/{team_id}/members
# ============================================================
@router.get("/{team_id}/members", response_model=list[TeamMemberOut])
def list_team_members(
    team_id: UUID,
    admin=Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    """
    Returns all members of a specific team (with nested user + role).
    """
    members = (
        db.query(TeamMember)
        .options(
            joinedload(TeamMember.user),
            joinedload(TeamMember.team_role),
        )
        .filter(TeamMember.team_id == team_id)
        .all()
    )

    return members


# ============================================================
# ADD USER TO TEAM
# /teams/{team_id}/members
# ============================================================
@router.post(
    "/{team_id}/members",
    response_model=TeamMemberOut,
    status_code=status.HTTP_201_CREATED,
)
def add_team_member(
    team_id: UUID,
    data: TeamMemberCreate,
    admin=Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    """
    Adds a user to a team with optional role.
    """

    # Validate team
    team = db.query(Team).filter(Team.id == team_id).first()
    if not team:
        raise HTTPException(status_code=404, detail="Team not found")

    # Validate user
    user = db.query(User).filter(User.id == data.user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    # Ensure user belongs to the same org
    if user.org_id != team.org_id:
        raise HTTPException(
            status_code=400,
            detail="User must belong to the same organization as the team",
        )

    # Validate role
    if data.team_role_id:
        role = db.query(TeamRole).filter(TeamRole.id == data.team_role_id).first()
        if not role:
            raise HTTPException(status_code=404, detail="Team role not found")

    # Prevent duplicate
    existing = (
        db.query(TeamMember)
        .filter(
            TeamMember.team_id == team_id,
            TeamMember.user_id == data.user_id,
        )
        .first()
    )
    if existing:
        raise HTTPException(status_code=400, detail="User is already a team member")

    # Create
    member = TeamMember(
        team_id=team_id,
        user_id=data.user_id,
        team_role_id=data.team_role_id,
    )

    db.add(member)
    db.commit()

    # Reload with relationships
    member = (
        db.query(TeamMember)
        .options(
            joinedload(TeamMember.user),
            joinedload(TeamMember.team_role),
        )
        .filter(TeamMember.id == member.id)
        .first()
    )

    return member


# ============================================================
# UPDATE TEAM MEMBER ROLE
# /teams/{team_id}/members/{member_id}
# ============================================================
@router.put("/{team_id}/members/{member_id}", response_model=TeamMemberOut)
def update_team_member(
    team_id: UUID,
    member_id: UUID,
    data: TeamMemberUpdate,
    admin=Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    """
    Updates a team member's role (or removes role).
    """

    member = (
        db.query(TeamMember)
        .filter(
            TeamMember.id == member_id,
            TeamMember.team_id == team_id,
        )
        .first()
    )

    if not member:
        raise HTTPException(status_code=404, detail="Team member not found")

    # Validate role
    if data.team_role_id:
        role = db.query(TeamRole).filter(TeamRole.id == data.team_role_id).first()
        if not role:
            raise HTTPException(status_code=404, detail="Team role not found")
        member.team_role_id = data.team_role_id
    else:
        member.team_role_id = None

    db.commit()

    # Reload with relationships
    member = (
        db.query(TeamMember)
        .options(
            joinedload(TeamMember.user),
            joinedload(TeamMember.team_role),
        )
        .filter(TeamMember.id == member_id)
        .first()
    )

    return member


# ============================================================
# REMOVE USER FROM TEAM
# /teams/{team_id}/members/{member_id}
# ============================================================
@router.delete("/{team_id}/members/{member_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_team_member(
    team_id: UUID,
    member_id: UUID,
    admin=Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    """
    Removes a user from a team.
    """

    member = (
        db.query(TeamMember)
        .filter(
            TeamMember.id == member_id,
            TeamMember.team_id == team_id,
        )
        .first()
    )

    if not member:
        raise HTTPException(status_code=404, detail="Team member not found")

    db.delete(member)
    db.commit()
    return None
