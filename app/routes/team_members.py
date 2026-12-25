from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session, joinedload
from uuid import UUID

from app.db import get_db
from app.core.security import (
    get_current_user,
    require_same_org,
)
from app.core.policies import (
    assert_can_read_teams,
    assert_can_write_teams,
)

from app.models import Team, User, TeamMember, TeamRole
from app.models.enums import RoleType
from app.models.school_class import SchoolClass
from app.routes.classes import enroll_team_players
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
# Capability: teams:read
# ============================================================
@router.get("/{team_id}/members", response_model=list[TeamMemberOut])
def list_team_members(
    team_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    team = db.query(Team).filter(Team.id == team_id).first()
    if not team:
        raise HTTPException(status_code=404, detail="Team not found")

    assert_can_read_teams(
        user=current_user,
        org_id=team.org_id,
    )

    from app.core.policies import assert_org_context_or_platform_admin

    assert_org_context_or_platform_admin(current_user)

    if current_user.org_id:
        require_same_org(team.org_id, current_user)


    members = (
        db.query(TeamMember)
        .options(
            joinedload(TeamMember.user),
            joinedload(TeamMember.team_role),
        )
        .filter(TeamMember.team_id == team_id)
        .all()
    )
    elsewhere: dict[UUID, list[str]] = {}
    for user_id, name in (
        db.query(TeamMember.user_id, Team.name)
        .join(Team, Team.id == TeamMember.team_id)
        .filter(TeamMember.user_id.in_([m.user_id for m in members]), TeamMember.team_id != team_id)
        .order_by(Team.name.asc())
    ):
        elsewhere.setdefault(user_id, []).append(name)
    for m in members:
        m.other_teams = elsewhere.get(m.user_id, [])
    return members


# ============================================================
# ADD USER TO TEAM
# Capability: teams:write
# ============================================================
@router.post(
    "/{team_id}/members",
    response_model=TeamMemberOut,
    status_code=status.HTTP_201_CREATED,
)
def add_team_member(
    team_id: UUID,
    data: TeamMemberCreate,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    team = db.query(Team).filter(Team.id == team_id).first()
    if not team:
        raise HTTPException(status_code=404, detail="Team not found")

    assert_can_write_teams(
        user=current_user,
        org_id=team.org_id,
    )

    from app.core.policies import assert_org_context_or_platform_admin

    assert_org_context_or_platform_admin(current_user)

    if current_user.org_id:
        require_same_org(team.org_id, current_user)


    # Locked, so two adds at the same moment can't put a player on two teams.
    user = db.query(User).filter(User.id == data.user_id).with_for_update(of=User).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    if user.org_id != team.org_id:
        raise HTTPException(
            status_code=400,
            detail="User must belong to the same organization as the team",
        )

    if data.team_role_id is not None:
        role = (
            db.query(TeamRole)
            .filter(TeamRole.id == data.team_role_id)
            .first()
        )
        if not role:
            raise HTTPException(status_code=404, detail="Team role not found")

    existing = (
        db.query(TeamMember)
        .filter(
            TeamMember.team_id == team_id,
            TeamMember.user_id == data.user_id,
        )
        .first()
    )
    if existing:
        raise HTTPException(
            status_code=400,
            detail="User is already a team member",
        )

    # A player is on one team at a time. Teachers and admins can be on several.
    if user.role == RoleType.player:
        old = db.query(TeamMember).filter(TeamMember.user_id == user.id).all()
        if old and not data.move:
            names = ", ".join(sorted(m.team.name for m in old))
            raise HTTPException(
                status_code=409,
                detail=f"{user.username} is on {names}. A player can only be on one team: move them instead.",
            )
        for m in old:
            db.delete(m)

    member = TeamMember(
        team_id=team_id,
        user_id=data.user_id,
        team_role_id=data.team_role_id,
    )

    db.add(member)
    db.flush()
    # A player who joins a team that is in a class becomes a student of it.
    if team.class_id is not None:
        klass = db.get(SchoolClass, team.class_id)
        if klass is not None:
            enroll_team_players(db, klass, [team_id])
    db.commit()

    return (
        db.query(TeamMember)
        .options(
            joinedload(TeamMember.user),
            joinedload(TeamMember.team_role),
        )
        .filter(TeamMember.id == member.id)
        .first()
    )


# ============================================================
# UPDATE TEAM MEMBER ROLE
# Capability: teams:write
# ============================================================
@router.put("/{team_id}/members/{member_id}", response_model=TeamMemberOut)
def update_team_member(
    team_id: UUID,
    member_id: UUID,
    data: TeamMemberUpdate,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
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

    team = db.query(Team).filter(Team.id == team_id).first()
    if not team:
        raise HTTPException(status_code=404, detail="Team not found")

    assert_can_write_teams(
        user=current_user,
        org_id=team.org_id,
    )

    from app.core.policies import assert_org_context_or_platform_admin

    assert_org_context_or_platform_admin(current_user)

    if current_user.org_id:
        require_same_org(team.org_id, current_user)


    if data.team_role_id is not None:
        role = (
            db.query(TeamRole)
            .filter(TeamRole.id == data.team_role_id)
            .first()
        )
        if not role:
            raise HTTPException(status_code=404, detail="Team role not found")
        member.team_role_id = data.team_role_id
    else:
        member.team_role_id = None

    db.commit()

    return (
        db.query(TeamMember)
        .options(
            joinedload(TeamMember.user),
            joinedload(TeamMember.team_role),
        )
        .filter(TeamMember.id == member_id)
        .first()
    )


# ============================================================
# REMOVE USER FROM TEAM
# Capability: teams:write
# ============================================================
@router.delete(
    "/{team_id}/members/{member_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_team_member(
    team_id: UUID,
    member_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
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

    team = db.query(Team).filter(Team.id == team_id).first()
    if not team:
        raise HTTPException(status_code=404, detail="Team not found")

    assert_can_write_teams(
        user=current_user,
        org_id=team.org_id,
    )

    from app.core.policies import assert_org_context_or_platform_admin

    assert_org_context_or_platform_admin(current_user)

    if current_user.org_id:
        require_same_org(team.org_id, current_user)


    db.delete(member)
    db.commit()
    return None
