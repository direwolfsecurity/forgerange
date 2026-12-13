# app/routes/team_equipment.py
#
# Range equipment given to teams (migration 016), and rangeplay's teams.csv.
# A device belongs to at most one team. Giving a device to a team takes it
# off any other team in the same organization.
#
# Records only: nothing here logs in to or changes a device. rangeplay on
# the Oxidized server does that, from the teams.csv this writes.

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from app.core.policies import assert_can_write_teams
from app.core.security import get_current_user
from app.db import get_db
from app.models import Team
from app.models.range_asset import RangeAsset
from app.models.team_asset import TeamAsset
from app.routes.range_assets import _sort_key
from app.schemas.team_equipment import EquipmentOut, TeamEquipmentIn
from app.services import range_feed
from app.services.team_equipment import (
    assert_team_access,
    is_platform_admin,
    seat_of,
    teams_csv,
)

router = APIRouter(tags=["Team equipment"])


def equipment_out(asset: RangeAsset, team: Team | None, *, show_team: bool) -> EquipmentOut:
    return EquipmentOut(
        id=asset.id,
        name=asset.name,
        kind=asset.kind,
        zone=asset.zone,
        role=asset.role,
        platform=asset.platform,
        mgmt_address=None if asset.mgmt_address is None else str(asset.mgmt_address),
        seat_network=None if asset.seat_network is None else str(asset.seat_network),
        seat=seat_of(asset),
        status=asset.status,
        team_id=team.id if (team and show_team) else None,
        team_name=team.name if (team and show_team) else None,
    )


def _team_or_404(db: Session, team_id: UUID) -> Team:
    team = db.get(Team, team_id)
    if team is None:
        raise HTTPException(status_code=404, detail="Team not found")
    return team


def team_equipment(db: Session, team: Team) -> list[EquipmentOut]:
    assets = (
        db.query(RangeAsset)
        .join(TeamAsset, TeamAsset.asset_id == RangeAsset.id)
        .filter(TeamAsset.team_id == team.id)
        .all()
    )
    return [equipment_out(a, team, show_team=True) for a in sorted(assets, key=_sort_key)]


@router.get("/api/teams/{team_id}/equipment", response_model=list[EquipmentOut])
def get_team_equipment(
    team_id: UUID, db: Session = Depends(get_db), user=Depends(get_current_user)
):
    team = _team_or_404(db, team_id)
    assert_team_access(user, team, write=False)
    return team_equipment(db, team)


@router.put("/api/teams/{team_id}/equipment", response_model=list[EquipmentOut])
def set_team_equipment(
    team_id: UUID,
    body: TeamEquipmentIn,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    """Replace the team's equipment with exactly these devices."""
    team = _team_or_404(db, team_id)
    assert_team_access(user, team, write=True)

    wanted = set(body.asset_ids)
    found = {a.id for a in db.query(RangeAsset).filter(RangeAsset.id.in_(wanted)).all()} if wanted else set()
    missing = wanted - found
    if missing:
        raise HTTPException(status_code=404, detail=f"{len(missing)} device(s) not found")

    # A device held by a team in ANOTHER organization is not ours to take.
    if wanted and not is_platform_admin(user):
        held = (
            db.query(TeamAsset, Team)
            .join(Team, Team.id == TeamAsset.team_id)
            .filter(TeamAsset.asset_id.in_(wanted))
            .all()
        )
        for link, other in held:
            if other.org_id != team.org_id:
                raise HTTPException(
                    status_code=409,
                    detail="A device you chose belongs to a team in another organization",
                )

    # Take off what is no longer wanted.
    dropped = db.query(TeamAsset).filter(TeamAsset.team_id == team.id)
    if wanted:
        dropped = dropped.filter(~TeamAsset.asset_id.in_(wanted))
    dropped.delete(synchronize_session=False)
    if wanted:
        # Take the chosen devices off any other team, then add the new ones.
        db.query(TeamAsset).filter(
            TeamAsset.asset_id.in_(wanted), TeamAsset.team_id != team.id
        ).delete(synchronize_session=False)
        have = {
            row.asset_id
            for row in db.query(TeamAsset).filter(TeamAsset.team_id == team.id).all()
        }
        for asset_id in wanted - have:
            db.add(TeamAsset(asset_id=asset_id, team_id=team.id))
    db.commit()
    # rangeplay's teams.csv on the backup server follows in a few seconds.
    range_feed.send_soon(getattr(user, "username", None) or "forgerange")
    return team_equipment(db, team)


def _org_for(user) -> UUID | None:
    return getattr(user, "org_id", None)


@router.get("/api/range/equipment", response_model=list[EquipmentOut])
def list_assignable_equipment(
    db: Session = Depends(get_db), user=Depends(get_current_user)
):
    """Every device that can be given to a team (not retired), with the
    team that has it now. For instructors choosing equipment."""
    admin = is_platform_admin(user)
    if not admin:
        org_id = _org_for(user)
        if org_id is None:
            raise HTTPException(status_code=403, detail="Insufficient privileges")
        assert_can_write_teams(user=user, org_id=org_id)

    rows = (
        db.query(RangeAsset, Team)
        .outerjoin(TeamAsset, TeamAsset.asset_id == RangeAsset.id)
        .outerjoin(Team, Team.id == TeamAsset.team_id)
        .filter(RangeAsset.status != "retired")
        .all()
    )
    out = []
    for asset, team in sorted(rows, key=lambda r: _sort_key(r[0])):
        mine = team is not None and (admin or team.org_id == _org_for(user))
        item = equipment_out(asset, team, show_team=mine)
        if team is not None and not mine:
            item.team_id = None
            item.team_name = None
            # Taken by another organization's team: say so without naming it.
            item.status = f"{asset.status} (taken)"
        out.append(item)
    return out


@router.get("/api/range/teams.csv")
def download_teams_csv(db: Session = Depends(get_db), user=Depends(get_current_user)):
    """rangeplay's teams.csv (team,seat), from this organization's teams.
    A platform admin with no organization gets every team."""
    admin = is_platform_admin(user)
    org_id = _org_for(user)
    if not admin:
        if org_id is None:
            raise HTTPException(status_code=403, detail="Insufficient privileges")
        assert_can_write_teams(user=user, org_id=org_id)

    query = (
        db.query(Team, RangeAsset)
        .join(TeamAsset, TeamAsset.team_id == Team.id)
        .join(RangeAsset, RangeAsset.id == TeamAsset.asset_id)
    )
    if org_id is not None:
        query = query.filter(Team.org_id == org_id)
    rows = sorted(query.all(), key=lambda r: (r[0].name.lower(), _sort_key(r[1])))
    return Response(
        content=teams_csv((team.name, asset) for team, asset in rows),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="teams.csv"'},
    )
