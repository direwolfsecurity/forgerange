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
from app.models import Team, TeamMember
from app.models.proxmox_signin import ProxmoxSignin
from app.models.range_asset import RangeAsset
from app.models.self_register import AssetService, TeamMarker
from app.models.team_asset import TeamAsset
from app.routes.range_assets import _sort_key
from app.schemas.team_equipment import (
    EquipmentOut,
    ServerHostIn,
    ServiceOut,
    TeamCheckIn,
    TeamCheckOut,
    TeamEquipmentIn,
    TeamLiveOut,
)
from app.services import checker_feed, checker_live, range_feed, team_live
from app.services.proxmox_signin import PATH as SIGNIN_PATH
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


# Virtual machines and containers are servers. Everything else has a power
# plug and is hardware (a Pi or PLC may serve things too).
SERVER_KINDS = {"vm", "container"}


def _team_assets(db: Session, team: Team) -> list[RangeAsset]:
    assets = (
        db.query(RangeAsset)
        .join(TeamAsset, TeamAsset.asset_id == RangeAsset.id)
        .filter(TeamAsset.team_id == team.id)
        .all()
    )
    return sorted(assets, key=_sort_key)


def team_equipment(db: Session, team: Team) -> list[EquipmentOut]:
    """The team's devices, with what each serves and what each server runs on."""
    assets = _team_assets(db, team)
    ids = [a.id for a in assets]
    services: dict = {}
    if ids:
        rows = (
            db.query(AssetService)
            .filter(AssetService.asset_id.in_(ids))
            .order_by(AssetService.port, AssetService.service)
            .all()
        )
        for svc in rows:
            services.setdefault(svc.asset_id, []).append(
                ServiceOut(id=svc.id, service=svc.service, address=str(svc.address),
                           port=svc.port, proto=svc.proto)
            )
    marker_row = db.get(TeamMarker, team.id)
    networks = checker_live.team_networks(assets)
    hosts = [a.name for a in assets if a.kind == "hypervisor"]
    only_host = hosts[0] if len(hosts) == 1 else None

    one_login = {row.asset_id for row in db.query(ProxmoxSignin).filter(ProxmoxSignin.asset_id.in_(ids))} if ids else set()

    out = []
    for a in assets:
        item = equipment_out(a, team, show_team=True)
        if a.id in one_login:
            item.open_url = f"{SIGNIN_PATH}/open/{a.id}"
        item.is_server = a.kind in SERVER_KINDS
        item.host = a.host or None
        if item.is_server:
            inside = str(a.mgmt_address) if a.mgmt_address else None
            item.outside_address = checker_live.outside_address(a, inside, networks)
            if a.host:
                item.runs_on = a.host
            elif only_host:
                item.runs_on = only_host
                item.runs_on_guessed = True
        item.services = services.get(a.id, [])
        item.added_by = a.added_by
        if a.added_by == "self_register":
            item.marker = marker_row.marker if marker_row else None
            # dw-register sets updated_at every time it runs.
            item.last_check_in = a.updated_at
        out.append(item)
    return out


@router.get("/api/teams/{team_id}/equipment", response_model=list[EquipmentOut])
def get_team_equipment(
    team_id: UUID, db: Session = Depends(get_db), user=Depends(get_current_user)
):
    team = _team_or_404(db, team_id)
    assert_team_access(user, team, write=False)
    return team_equipment(db, team)


@router.put("/api/teams/{team_id}/equipment/{asset_id}/host", response_model=list[EquipmentOut])
def set_server_host(
    team_id: UUID,
    asset_id: UUID,
    body: ServerHostIn,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    """Say which of the team's Proxmox hosts a server runs on (or none)."""
    team = _team_or_404(db, team_id)
    assert_team_access(user, team, write=True)
    assets = _team_assets(db, team)
    asset = next((a for a in assets if a.id == asset_id), None)
    if asset is None:
        raise HTTPException(status_code=404, detail="That device is not on this team")
    if asset.kind not in SERVER_KINDS:
        raise HTTPException(status_code=400, detail="Only a VM or container runs on a host")
    host = (body.host or "").strip() or None
    if host is not None and host not in {a.name for a in assets if a.kind == "hypervisor"}:
        raise HTTPException(status_code=400, detail="Pick one of this team's Proxmox hosts")
    asset.host = host
    db.commit()
    return team_equipment(db, team)


def _assert_member_or_reader(db: Session, user, team: Team) -> None:
    """Players see their own team; instructors see the teams they manage."""
    user_id = getattr(user, "id", None)
    if user_id is not None:
        member = (
            db.query(TeamMember)
            .filter(TeamMember.team_id == team.id, TeamMember.user_id == user_id)
            .first()
        )
        if member is not None:
            return
    assert_team_access(user, team, write=False)


@router.get("/api/teams/{team_id}/live", response_model=TeamLiveOut)
def get_team_live(team_id: UUID, db: Session = Depends(get_db), user=Depends(get_current_user)):
    """Is each of the team's devices and services answering right now?
    Hardware: pinged by this server (ping or TCP connect), kept a minute.
    Services and servers: what the service checker found last (it checks
    them from outside the team firewall). Without a checker set up, this
    server does a plain TCP connect instead."""
    team = _team_or_404(db, team_id)
    _assert_member_or_reader(db, user, team)
    assets = _team_assets(db, team)
    status_of = {a.id: a.status for a in assets}
    hardware = [a for a in assets if a.kind not in SERVER_KINDS]
    devices = [
        {"id": str(a.id), "status": a.status,
         "mgmt_address": str(a.mgmt_address) if a.mgmt_address else None}
        for a in (hardware if checker_feed.configured() else assets)
    ]
    rows = []
    if assets:
        rows = db.query(AssetService).filter(AssetService.asset_id.in_(list(status_of))).all()

    if not checker_feed.configured():
        services = [{"id": str(svc.id), "address": str(svc.address), "port": svc.port, "proto": svc.proto,
                     "device_status": status_of[svc.asset_id]} for svc in rows]
        return team_live.team_live(devices, services)

    out = team_live.team_live(devices, [])
    out["source"] = "checker"
    try:
        entries = checker_live.live(team.name)["entries"]
    except checker_feed.CheckerError as err:
        entries = []
        out["checker_error"] = str(err)
    by_id = {e["service"]: e for e in entries}
    mine = checker_live.registered(db, team)
    per_asset: dict[str, list[dict]] = {}
    for s in mine:
        entry = by_id.get(s["id"])
        if entry is None:
            # The path's own service checks the same thing (website at .80).
            entry = next((e for e in entries if e.get("address") == s["address"]
                          and e["service"] == (s.get("check") or "")), None)
        live = team_live.from_entry(entry)
        out["services"][s["service_row"]] = live
        per_asset.setdefault(s["asset_id"], []).append(live)
    for a in assets:
        if a.kind in SERVER_KINDS:
            out["devices"][str(a.id)] = team_live.worst(per_asset.get(str(a.id), []))
    return out


@router.post("/api/teams/{team_id}/check", response_model=TeamCheckOut)
def check_team_now(team_id: UUID, body: TeamCheckIn, db: Session = Depends(get_db),
                   user=Depends(get_current_user)):
    """The Check buttons: ask the service checker to check this team's
    services now (or one server's). Unscored. Each button works once a
    minute (the checker says how long to wait)."""
    team = _team_or_404(db, team_id)
    _assert_member_or_reader(db, user, team)
    address = None
    if body.asset_id is not None:
        assets = _team_assets(db, team)
        asset = next((a for a in assets if a.id == body.asset_id), None)
        if asset is None:
            raise HTTPException(status_code=404, detail="That server is not on this team")
        inside = str(asset.mgmt_address) if asset.mgmt_address else None
        address = checker_live.outside_address(asset, inside, checker_live.team_networks(assets))
        if address is None:
            raise HTTPException(status_code=409, detail="ForgeRange doesn't know this server's outside address yet. "
                                                         "Run dw-register on it again.")
    try:
        checker_live.sync(db)
        done = checker_live.check_now(team.name, address)
    except checker_feed.CheckerError as err:
        if err.status == 429:
            raise HTTPException(status_code=429, detail=f"Checked less than a minute ago. Try again in {err.wait} s.",
                                headers={"Retry-After": str(err.wait)})
        raise HTTPException(status_code=err.status, detail=str(err))
    return TeamCheckOut(checked=done.get("checked", 0), inside_left_to_agent=done.get("inside_left_to_agent", 0))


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
