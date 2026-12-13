from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    status,
    UploadFile,
    File,
)
from sqlalchemy.orm import Session
from uuid import UUID
from pathlib import Path
import os
import io
from PIL import Image

from app.services import range_feed
from app.db import get_db
from app.core.security import get_current_user
from app.core.policies import (
    assert_can_read_teams,
    assert_can_write_teams,
    assert_platform_admin,
    assert_org_context_or_platform_admin,
)
from app.models import Team, Organization
from app.schemas.teams import TeamCreate, TeamUpdate, TeamOut

router = APIRouter(
    prefix="/api/teams",
    tags=["Teams"],
)

UPLOAD_DIR = Path("/opt/forgerange/uploads/team-logos")
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

# ============================================================
# LIST TEAMS
# ============================================================

@router.get("", response_model=list[TeamOut])
def list_teams(
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    assert_org_context_or_platform_admin(user)

    # Platform admin sees all teams
    if not user.org_id:
        return (
            db.query(Team)
            .order_by(Team.name.asc())
            .all()
        )

    # Org-scoped user sees only their org
    assert_can_read_teams(user=user, org_id=user.org_id)

    return (
        db.query(Team)
        .filter(Team.org_id == user.org_id)
        .order_by(Team.name.asc())
        .all()
    )



@router.post("", response_model=TeamOut, status_code=status.HTTP_201_CREATED)
def create_team(
    data: TeamCreate,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    # Allow org-scoped users OR platform admin
    assert_org_context_or_platform_admin(user)

    # Org-scoped write permission
    assert_can_write_teams(user=user, org_id=user.org_id)

    # Determine target org
    org_id = data.org_id or user.org_id

    # Cross-org creation requires platform admin
    if data.org_id and data.org_id != user.org_id:
        assert_platform_admin(user)

    org = db.query(Organization).filter(Organization.id == org_id).first()
    if not org:
        raise HTTPException(400, "Organization not found")

    existing = (
        db.query(Team)
        .filter(Team.org_id == org_id, Team.name == data.name)
        .first()
    )
    if existing:
        raise HTTPException(
            400,
            "Team name already exists in this organization",
        )

    team = Team(
        name=data.name,
        org_id=org_id,
        color=data.color,
    )

    db.add(team)
    db.commit()
    db.refresh(team)
    return team


# ============================================================
# GET TEAM
# ============================================================

@router.get("/{team_id}", response_model=TeamOut)
def get_team(
    team_id: UUID,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    team = db.query(Team).filter(Team.id == team_id).first()
    if not team:
        raise HTTPException(404, "Team not found")

    assert_can_read_teams(user=user, org_id=team.org_id)
    return team


# ============================================================
# UPDATE TEAM
# ============================================================

@router.put("/{team_id}", response_model=TeamOut)
def update_team(
    team_id: UUID,
    data: TeamUpdate,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    team = db.query(Team).filter(Team.id == team_id).first()
    if not team:
        raise HTTPException(404, "Team not found")

    assert_can_write_teams(user=user, org_id=team.org_id)

    if data.name is not None:
        team.name = data.name

    if data.color is not None:
        team.color = data.color

    if data.org_id and data.org_id != team.org_id:
        assert_platform_admin(user)

        org = db.query(Organization).filter(Organization.id == data.org_id).first()
        if not org:
            raise HTTPException(400, "Organization not found")

        team.org_id = data.org_id

    db.commit()
    db.refresh(team)
    if data.name is not None:
        # The name is rangeplay's team group: the backup server gets it again.
        range_feed.send_soon(getattr(user, "username", None) or "forgerange")
    return team


# ============================================================
# DELETE TEAM (PLATFORM ONLY)
# ============================================================

@router.delete("/{team_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_team(
    team_id: UUID,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    assert_platform_admin(user)

    team = db.query(Team).filter(Team.id == team_id).first()
    if not team:
        raise HTTPException(404, "Team not found")

    db.delete(team)
    db.commit()
    range_feed.send_soon(getattr(user, "username", None) or "forgerange")
    return None
