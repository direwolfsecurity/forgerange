# app/routes/team_server_setup.py
#
# Admin -> Proxmox -> Add server, for a student team's Proxmox server.
#
#   look   reads the server and answers with everything setup would do. Changes nothing.
#   add    "Just add it": puts the server in the Range Inventory. Doesn't touch the server.
#   start  adds it, makes the team's bridge, and makes ForgeRange's own small login.
#   downloads  has the server download an installer and a container template.
#
# After start, the page turns on one login and locks the server down with the
# calls that are there for that already (team_proxmox.py). The typed password is
# sent with each call and never stored.

from __future__ import annotations

from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.security import fernet_encrypt
from app.db import get_db
from app.models import ProxmoxNode, Team
from app.models.range_asset import RangeAsset
from app.models.team_asset import TeamAsset
from app.routes import team_proxmox as servers
from app.routes.practice_servers import _host, api_url_for
from app.services import range_feed
from app.services.lockdown import setup
from app.services.lockdown.apply import make_plan, may_run
from app.services.lockdown.downloads import Downloads
from app.services.lockdown.inspect import CannotSee, inspect_server
from app.services.operations.admin_log import log_admin
from app.services.practice.server_setup import SetupError
from app.services.range_autoadd import ROLE_WORDS, record_asset
from app.services.team_snapshots import _host as host_of

router = APIRouter(prefix="/api/team-proxmox/setup", tags=["Proxmox"])

USED_AS = {"practice": "a practice server", "infrastructure": "a server for the range's own services",
           "red": "a red team server"}


class ServerIn(BaseModel):
    ip: str
    name: str = Field("", max_length=63)
    team_id: Optional[UUID] = None


class LoginIn(ServerIn):
    username: str = "root@pam"
    password: str = Field(min_length=1, repr=False)
    fingerprint: str


class LookIn(LoginIn):
    one_login: bool = False          # list what lockdown does once one login is on


class StartIn(LoginIn):
    bridge_card: Optional[str] = None


class DownloadsIn(LoginIn):
    kali: bool = False


def _node_at(db: Session, host: str) -> Optional[ProxmoxNode]:
    return next((n for n in db.query(ProxmoxNode).all() if host_of(n.ip_address) == host), None)


def _not_something_else(db: Session, host: str) -> None:
    node = _node_at(db, host)
    if node is not None and node.role in USED_AS:
        raise HTTPException(status_code=409, detail=f"{host} is already in ForgeRange as {USED_AS[node.role]} "
                                                    f"({node.name}). Edit it in the list first if that changed.")


def _team(db: Session, team_id: Optional[UUID]) -> Optional[Team]:
    if team_id is None:
        return None
    team = db.get(Team, team_id)
    if team is None:
        raise HTTPException(status_code=404, detail="Team not found")
    return team


def _team_now(db: Session, host: str) -> Optional[Team]:
    """The team that has this server already."""
    return (db.query(Team).join(TeamAsset, TeamAsset.team_id == Team.id)
            .join(RangeAsset, RangeAsset.id == TeamAsset.asset_id)
            .filter(RangeAsset.mgmt_address == host, RangeAsset.kind == "hypervisor").first())


def _add(db: Session, host: str, name: str, team: Optional[Team]) -> RangeAsset:
    _not_something_else(db, host)
    asset, _ = record_asset(db, added_by="proxmox_server", added_ref=host, name=name.strip() or f"pve-{host}",
                            kind="hypervisor", zone="seat", role=ROLE_WORDS["blue"], platform="Proxmox VE",
                            mgmt_address=host, login_user="root")
    if asset.kind != "hypervisor":
        db.rollback()
        raise HTTPException(status_code=409, detail=f"The Range Inventory has {host} as something else ({asset.name}).")
    asset.zone = "seat"              # an older "Add node" put team servers in another zone
    held = db.query(TeamAsset).filter(TeamAsset.asset_id == asset.id).first()
    if team is not None and held is None:
        db.add(TeamAsset(asset_id=asset.id, team_id=team.id))
    elif team is not None and held.team_id != team.id:
        db.rollback()
        raise HTTPException(status_code=409, detail=f"{asset.name} belongs to another team. "
                                                    "Take it off that team's equipment first.")
    db.flush()
    return asset


def _read(db: Session, body: LoginIn, host: str, *, one_login: bool = False):
    """Log in with the typed password and read the server."""
    team = _team(db, body.team_id) or _team_now(db, host)
    try:
        api = servers.typed_write_api(host, servers._same_certificate(host, body.fingerprint),
                                      body.username, body.password)
        seen = inspect_server(servers.ReadOnly(api.get), team_users=servers._players(db, team),
                              own_logins=[setup.TOKEN_ID], login=body.username, assume_one_login=one_login,
                              backups=servers.backups_for(db, host))
    except (CannotSee, SetupError) as e:
        raise HTTPException(status_code=422, detail=str(e)[:300])
    if not may_run(seen, body.username):
        raise HTTPException(status_code=422, detail=f"{body.username} is not a staff account on this server.")
    return api, seen, team


@router.post("/look", dependencies=[Depends(servers._platform_admin)])
def look(body: LookIn, db: Session = Depends(get_db)):
    host = _host(body.ip)
    _not_something_else(db, host)
    _, seen, _ = _read(db, body, host, one_login=body.one_login)
    report, plan = seen.report, make_plan(seen, setting_up=True)
    try:
        bridge = setup.bridge_choice(seen.api, report.node)
    except SetupError as e:
        raise HTTPException(status_code=502, detail=str(e)[:300])
    # Someone is using it already: the page then suggests to only add it.
    in_use = bool(report.guests) or any(a["enabled"] and a["kind"] in ("team", "other") for a in report.accounts)
    return {"node": report.node, "version": report.version, "in_use": in_use, "guests": len(report.guests),
            "bridge": bridge, "report": servers._report_out(report), "plan": servers._plan_out(plan)}


@router.post("/add", status_code=201)
def just_add(body: ServerIn, db: Session = Depends(get_db), user=Depends(servers._platform_admin)):
    asset = _add(db, _host(body.ip), body.name, _team(db, body.team_id))
    log_admin(db, actor_id=getattr(user, "id", None), kind="server.add", server=asset.name,
              target=_host(body.ip), detail="Added as a team server. Nothing on it was changed")
    db.commit()
    range_feed.send_soon(getattr(user, "username", None) or "forgerange")
    return {"asset_id": str(asset.id), "name": asset.name}


@router.post("/start", status_code=201)
def start(body: StartIn, db: Session = Depends(get_db), user=Depends(servers._platform_admin)):
    host = _host(body.ip)
    _not_something_else(db, host)
    api, seen, team = _read(db, body, host)
    if seen.clustered:
        raise HTTPException(status_code=409, detail="This server is in a Proxmox cluster. "
                                                    "A team server has to stand alone.")
    # Saved first: when a step below fails, the server is in the list and setup can run again.
    asset = _add(db, host, body.name or seen.report.node, team)
    db.commit()
    done: list[str] = []
    error = ""
    try:
        if body.bridge_card:
            done.append(setup.make_bridge(api, seen.report.node, body.bridge_card))
        secret = setup.make_login(api)
        _save_login(db, asset, host, body.fingerprint, secret)
        done.append("ForgeRange has its own login, to read and take snapshots")
    except SetupError as e:
        error = str(e)[:300]
    log_admin(db, actor_id=getattr(user, "id", None), kind="server.setup", server=asset.name,
              target=team.name if team else None, ok=not error,
              detail="Team server: " + "; ".join(done + ([f"stopped: {error}"] if error else [])))
    db.commit()
    range_feed.send_soon(getattr(user, "username", None) or "forgerange")
    return {"asset_id": str(asset.id), "name": asset.name, "done": done, "error": error}


@router.post("/downloads")
def download(body: DownloadsIn, db: Session = Depends(get_db), user=Depends(servers._platform_admin)):
    host = _host(body.ip)
    _not_something_else(db, host)
    api, seen, team = _read(db, body, host)
    got = Downloads(api, seen.report.node)
    got.run(kali=body.kali)
    log_admin(db, actor_id=getattr(user, "id", None), kind="server.downloads", server=body.name or host,
              target=team.name if team else None, ok=not got.failed,
              detail="; ".join([f"Downloading {n}" for n in got.started] + got.failed) or "Nothing left to download")
    db.commit()
    return {"started": got.started, "already": got.already, "failed": got.failed}


def _save_login(db: Session, asset: RangeAsset, host: str, fingerprint: str, secret: str) -> None:
    node = _node_at(db, host)
    if node is None:
        node = ProxmoxNode(name=asset.name, ip_address=host, api_url=api_url_for(host), role="blue",
                           practice_labs=False)
        db.add(node)
    # Replaces a root password an older "Add node" saved.
    node.username, node.password_encrypted = setup.TOKEN_ID, fernet_encrypt(secret)
    node.tls_fingerprint = servers.normalize_fingerprint(fingerprint)
    node.role, node.status = "blue", "online"
    db.flush()
