# app/routes/range_status.py
#
# GET /api/range/status: is each inventory device answering, and is it
# backed up? Platform admin only, read-only, cached for a minute (see
# app/services/range_status.py). The browser never talks to the devices.

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.policies import assert_can_operate_range
from app.core.security import get_current_user
from app.db import get_db
from app.models import Team
from app.models.range_asset import RangeAsset
from app.models.team_asset import TeamAsset
from app.schemas.range_asset import RangeStatusOut
from app.services import checker_feed, checker_live
from app.services import range_status as status_service
from app.services.range_map import build_map

router = APIRouter(prefix="/api/range", tags=["Range"])


def _platform_admin(user=Depends(get_current_user)):
    assert_can_operate_range(user)
    return user


@router.get("/status", response_model=RangeStatusOut)
def get_range_status(
    refresh: bool = False,
    db: Session = Depends(get_db),
    _user=Depends(_platform_admin),
):
    # A team's own servers sit behind the team's firewall, on addresses
    # every team reuses (10.9.9.x). Nothing out here can reach those, so
    # what the service checker found is used instead of a ping.
    behind = set()
    if checker_feed.configured():
        behind = {link.asset_id for link in db.query(TeamAsset).all()}
    assets = [
        {
            "id": str(a.id),
            "name": a.name,
            "status": a.status,
            "by_checker": a.id in behind and a.zone == "seat" and a.kind in ("vm", "container"),
            "mgmt_address": str(a.mgmt_address) if a.mgmt_address else None,
            "oxidized_name": a.oxidized_name,
        }
        for a in db.query(RangeAsset).all()
    ]

    def server_states() -> dict[str, dict]:
        try:
            return checker_live.server_states(db)
        except checker_feed.CheckerError:
            return {}

    return status_service.range_status(assets, refresh=refresh, server_states=server_states)


@router.get("/map")
def get_range_map(
    db: Session = Depends(get_db),
    _user=Depends(_platform_admin),
):
    """The network map, worked out from the inventory's addresses (see
    app/services/range_map.py), with the team each device belongs to.
    Team members are shown by their login name (an alias), nothing else.
    Live status is not in here: the page reads GET /api/range/status."""
    assets = [
        {
            "id": str(a.id),
            "name": a.name,
            "kind": a.kind,
            "zone": a.zone,
            "role": a.role,
            "platform": a.platform,
            "mgmt_address": str(a.mgmt_address) if a.mgmt_address else None,
            "addresses": a.addresses or [],
            "seat_network": str(a.seat_network) if a.seat_network else None,
            "host": a.host,
            "login_user": a.login_user,
            "status": a.status,
        }
        for a in db.query(RangeAsset).all()
    ]
    team_of = {str(link.asset_id): str(link.team_id) for link in db.query(TeamAsset).all()}
    team_ids = set(team_of.values())
    teams = []
    if team_ids:
        for team in db.query(Team).filter(Team.id.in_(team_ids)).all():
            teams.append({
                "id": str(team.id),
                "name": team.name,
                "color": team.color,
                "members": [m.user.username for m in team.members if m.user is not None],
            })
    return build_map(assets, team_of, teams)
