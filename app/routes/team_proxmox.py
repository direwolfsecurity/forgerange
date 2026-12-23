# app/routes/team_proxmox.py
#
# Admin -> Proxmox -> Team servers: "Check permissions". Reads who can log in
# to a team's Proxmox server and what they may do, and compares it with
# lockdown (app/services/lockdown/). It never changes the server.
#
# It uses the login ForgeRange saved for that server. When there is none, or
# it can't read enough, the admin types root's password once. That password
# is only in memory for the check: never in the database, a log or a reply.

from __future__ import annotations

from dataclasses import asdict
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.policies import assert_platform_admin
from app.core.security import get_current_user
from app.db import get_db
from app.models import ProxmoxNode, Team, TeamMember, User
from app.models.enums import RoleType
from app.models.range_asset import RangeAsset
from app.models.team_asset import TeamAsset
from app.routes.practice_servers import PROXMOX_PORT, api_url_for
from app.services.lockdown.inspect import CannotSee, inspect_server
from app.services.operations.admin_log import log_admin
from app.services.practice.server_setup import ProxmoxRootApi, SetupError
from app.services.team_snapshots import _host as host_of
from runtime.proxmox_client import ProxmoxAPIError, ProxmoxAuthFailed
from runtime.proxmox_tls import fetch_fingerprint, normalize_fingerprint

router = APIRouter(prefix="/api/team-proxmox", tags=["Proxmox"])


def _platform_admin(user=Depends(get_current_user)):
    assert_platform_admin(user)
    return user


class ReadOnly:
    """Only passes reads on, so a check can't change a server by mistake."""

    def __init__(self, get):
        self.get = get


def saved_api(node_id) -> ReadOnly:
    """Seam for tests: the login ForgeRange has for this server."""
    from runtime.proxmox_client import ProxmoxClient
    return ReadOnly(ProxmoxClient(str(node_id)).api_get)


def typed_api(host: str, fingerprint: str, username: str, password: str) -> ReadOnly:
    """Seam for tests: a login typed once, over the pinned connection."""
    return ReadOnly(ProxmoxRootApi(api_url_for(host), fingerprint, username, password).get)


def presented_fingerprint(host: str) -> str:
    """Seam for tests: the certificate the server presents right now."""
    return fetch_fingerprint(host, PROXMOX_PORT)


# -- which servers ------------------------------------------------------------


def _team_servers(db: Session):
    return (db.query(RangeAsset, Team)
            .outerjoin(TeamAsset, TeamAsset.asset_id == RangeAsset.id)
            .outerjoin(Team, Team.id == TeamAsset.team_id)
            .filter(RangeAsset.kind == "hypervisor", RangeAsset.status != "retired",
                    or_(TeamAsset.team_id.isnot(None), RangeAsset.zone == "seat")))


def _saved_node(db: Session, asset: RangeAsset) -> Optional[ProxmoxNode]:
    address = host_of(asset.mgmt_address)
    if address is None:
        return None
    return next((n for n in db.query(ProxmoxNode).all() if host_of(n.ip_address) == address), None)


@router.get("/servers", dependencies=[Depends(_platform_admin)])
def list_team_servers(db: Session = Depends(get_db)):
    rows = _team_servers(db).order_by(RangeAsset.name).all()
    out = []
    for asset, team in rows:
        node = _saved_node(db, asset)
        out.append({"asset_id": str(asset.id), "name": asset.name, "address": host_of(asset.mgmt_address),
                    "team_name": team.name if team else None, "saved_login": node.username if node else None})
    return out


# -- the check ----------------------------------------------------------------


class CheckIn(BaseModel):
    """All empty: use the saved login. Otherwise all three, used once."""
    username: str = "root@pam"
    password: Optional[str] = Field(None, repr=False)
    fingerprint: Optional[str] = None


def _login_once(host: str, body: CheckIn) -> ReadOnly:
    try:
        confirmed = normalize_fingerprint(body.fingerprint or "")
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    try:
        now = presented_fingerprint(host)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=f"Could not reach {host} ({e.__class__.__name__})")
    if now != confirmed:
        raise HTTPException(status_code=409, detail="The server now presents a different certificate. Check it again.")
    return typed_api(host, confirmed, body.username, body.password or "")


@router.post("/servers/{asset_id}/check")
def check_team_server(asset_id: UUID, body: CheckIn, db: Session = Depends(get_db), user=Depends(_platform_admin)):
    row = _team_servers(db).filter(RangeAsset.id == asset_id).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Not a team Proxmox server in the Range Inventory")
    asset, team = row
    host = host_of(asset.mgmt_address)
    if host is None:
        raise HTTPException(status_code=422, detail=f"{asset.name} has no management address in the Range Inventory")
    node = _saved_node(db, asset)
    typed = bool(body.password)
    if not typed and node is None:
        return {"status": "needs_login", "reason": "ForgeRange has no saved login for this server."}

    team_users = None
    if team is not None:
        team_users = [name for (name,) in db.query(User.username).join(TeamMember, TeamMember.user_id == User.id)
                      .filter(TeamMember.team_id == team.id, User.role == RoleType.player)]
    login = body.username if typed else node.username

    def log(ok: bool, detail: str) -> None:
        log_admin(db, actor_id=getattr(user, "id", None), kind="server.check", server=asset.name,
                  target=team.name if team else None, ok=ok, detail=detail)
        db.commit()

    try:
        api = _login_once(host, body) if typed else saved_api(node.id)
        report = inspect_server(api, team_users=team_users, own_logins=[node.username] if node else [], login=login)
    except (CannotSee, ProxmoxAuthFailed) as e:
        reason = str(e) if isinstance(e, CannotSee) else "Proxmox refused the saved login."
        log(False, f"Permissions check as {login}: {reason}")
        if typed:
            raise HTTPException(status_code=422, detail=reason)
        return {"status": "needs_login", "reason": reason}
    except (SetupError, ProxmoxAPIError) as e:
        log(False, f"Permissions check as {login}: {e}")
        raise HTTPException(status_code=502, detail=str(e)[:300])

    count = {level: sum(f.level == level for f in report.findings) for level in ("fix", "look", "unknown")}
    log(True, f"Permissions check as {login} (nothing changed): {count['fix']} to fix, "
              f"{count['look']} to look at, {count['unknown']} could not be read")
    return {"status": "done", "report": {**asdict(report), "locked": report.locked}}
