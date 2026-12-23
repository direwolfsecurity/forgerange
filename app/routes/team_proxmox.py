# app/routes/team_proxmox.py
#
# Admin -> Proxmox -> Team servers.
#
# "Check permissions" reads who can log in to a team's Proxmox server and what
# they may do, and compares it with lockdown (app/services/lockdown/). It never
# changes the server. It also answers with the plan: what "Lock down" would do.
#
# "Lock down" runs that plan. It always needs a password typed for it, and
# refuses when the server is no longer as the admin saw it. New accounts'
# passwords are in the answer once, and kept nowhere.
#
# The check uses the login ForgeRange saved for that server. When there is none, or
# it can't read enough, the admin types root's password once. That password
# is only in memory for the check: never in the database, a log or a reply.

from __future__ import annotations

from dataclasses import asdict
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.policies import assert_platform_admin
from app.core.security import get_current_user
from app.db import get_db
from app.models import ProxmoxNode, Team, TeamMember, User
from app.models.enums import RoleType
from app.models.range_asset import RangeAsset
from app.models.team_asset import TeamAsset
from app.routes.practice_servers import PROXMOX_PORT, api_url_for
from app.services.lockdown.apply import Plan, make_plan, may_run, run_plan
from app.services.lockdown.inspect import CannotSee, Report, inspect_server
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


def typed_write_api(host: str, fingerprint: str, username: str, password: str) -> ProxmoxRootApi:
    """Seam for tests: the same login, allowed to change the server (lockdown only)."""
    return ProxmoxRootApi(api_url_for(host), fingerprint, username, password)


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


class LockIn(BaseModel):
    username: str = "root@pam"
    password: str = Field(min_length=1, repr=False)
    fingerprint: str
    plan: str                        # the key of the plan the admin saw


def _same_certificate(host: str, fingerprint: str) -> str:
    """The confirmed certificate, or an error when the server shows another one now."""
    try:
        confirmed = normalize_fingerprint(fingerprint)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    try:
        now = presented_fingerprint(host)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=f"Could not reach {host} ({e.__class__.__name__})")
    if now != confirmed:
        raise HTTPException(status_code=409, detail="The server now presents a different certificate. Check it again.")
    return confirmed


def _plan_out(plan: Plan) -> dict:
    return {"key": plan.key, "steps": [s.text for s in plan.steps], "by_hand": plan.by_hand, "blocked": plan.blocked}


def _server(db: Session, asset_id: UUID) -> tuple[RangeAsset, Optional[Team], str]:
    row = _team_servers(db).filter(RangeAsset.id == asset_id).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Not a team Proxmox server in the Range Inventory")
    asset, team = row
    host = host_of(asset.mgmt_address)
    if host is None:
        raise HTTPException(status_code=422, detail=f"{asset.name} has no management address in the Range Inventory")
    return asset, team, host


def _players(db: Session, team: Optional[Team]) -> Optional[list[str]]:
    if team is None:
        return None
    return [name for (name,) in db.query(User.username).join(TeamMember, TeamMember.user_id == User.id)
            .filter(TeamMember.team_id == team.id, User.role == RoleType.player)]


@router.post("/servers/{asset_id}/check")
def check_team_server(asset_id: UUID, body: CheckIn, db: Session = Depends(get_db), user=Depends(_platform_admin)):
    asset, team, host = _server(db, asset_id)
    node = _saved_node(db, asset)
    typed = bool(body.password)
    if not typed and node is None:
        return {"status": "needs_login", "reason": "ForgeRange has no saved login for this server."}

    login = body.username if typed else node.username

    def log(ok: bool, detail: str) -> None:
        log_admin(db, actor_id=getattr(user, "id", None), kind="server.check", server=asset.name,
                  target=team.name if team else None, ok=ok, detail=detail)
        db.commit()

    try:
        if typed:
            api = typed_api(host, _same_certificate(host, body.fingerprint or ""), body.username, body.password or "")
        else:
            api = saved_api(node.id)
        seen = inspect_server(api, team_users=_players(db, team), own_logins=[node.username] if node else [],
                              login=login)
    except (CannotSee, ProxmoxAuthFailed) as e:
        reason = str(e) if isinstance(e, CannotSee) else "Proxmox refused the saved login."
        log(False, f"Permissions check as {login}: {reason}")
        if typed:
            raise HTTPException(status_code=422, detail=reason)
        return {"status": "needs_login", "reason": reason}
    except (SetupError, ProxmoxAPIError) as e:
        log(False, f"Permissions check as {login}: {e}")
        raise HTTPException(status_code=502, detail=str(e)[:300])

    report = seen.report
    count = {level: sum(f.level == level for f in report.findings) for level in ("fix", "look", "unknown")}
    log(True, f"Permissions check as {login} (nothing changed): {count['fix']} to fix, "
              f"{count['look']} to look at, {count['unknown']} could not be read")
    return {"status": "done", "report": _report_out(report), "plan": _plan_out(make_plan(seen))}


def _report_out(report: Report) -> dict:
    return {**asdict(report), "locked": report.locked}


# -- lockdown -----------------------------------------------------------------


@router.post("/servers/{asset_id}/lock")
def lock_team_server(asset_id: UUID, body: LockIn, response: Response, db: Session = Depends(get_db),
                     user=Depends(_platform_admin)):
    asset, team, host = _server(db, asset_id)
    # Until this request's commit: one lockdown of a server at a time.
    if not db.scalar(select(func.pg_try_advisory_xact_lock(func.hashtext(f"lockdown:{asset.id}")))):
        raise HTTPException(status_code=409, detail="Another lockdown of this server is still running.")
    node = _saved_node(db, asset)
    own = [node.username] if node else []
    players = _players(db, team)

    def log(ok: bool, detail: str) -> None:
        log_admin(db, actor_id=getattr(user, "id", None), kind="server.lockdown", server=asset.name,
                  target=team.name if team else None, ok=ok, detail=detail)
        db.commit()

    try:
        api = typed_write_api(host, _same_certificate(host, body.fingerprint), body.username, body.password)
        seen = inspect_server(ReadOnly(api.get), team_users=players, own_logins=own, login=body.username)
    except (CannotSee, SetupError) as e:
        log(False, f"Lockdown as {body.username}, nothing changed: {e}")
        raise HTTPException(status_code=422, detail=str(e)[:300])
    plan = make_plan(seen)
    if not may_run(seen, body.username):
        raise HTTPException(status_code=422, detail=f"{body.username} is not a staff account on this server.")
    if plan.blocked:
        raise HTTPException(status_code=409, detail=plan.blocked)
    if plan.key != body.plan:
        raise HTTPException(status_code=409, detail="The server or the team changed since you saw the list. "
                                                    "Nothing was changed. Check permissions again.")

    result = run_plan(api, plan, seen.report.node)
    log(not result.failed, f"Lockdown as {body.username}: {len(result.done)} of {len(plan.steps)} changes made"
                           + (f". Stopped at: {result.failed}" if result.failed else ""))
    after = None
    try:
        after = _report_out(inspect_server(ReadOnly(api.get), team_users=players, own_logins=own,
                                           login=body.username).report)
    except Exception:  # noqa: BLE001 - the passwords below must still reach the admin
        pass
    response.headers["Cache-Control"] = "no-store"
    return {**asdict(result), "report": after}
