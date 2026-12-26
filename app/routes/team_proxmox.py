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
from datetime import datetime
from typing import Optional
from urllib.parse import urlsplit
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.policies import assert_platform_admin
from app.core.security import fernet_decrypt, get_current_user
from app.db import get_db
from app.models import ProxmoxNode, Team, TeamMember, User
from app.models.admin_event import AdminEvent
from app.models.enums import RoleType
from app.models.proxmox_signin import ProxmoxSignin
from app.models.range_asset import RangeAsset
from app.models.team_asset import TeamAsset
from app.routes.practice_servers import PROXMOX_PORT, TEAMS_READY, api_url_for, backup_server
from app.services import proxmox_signin
from app.services.infra.core_build import SshShell
from app.services.lockdown.backups import TeamBackups
from app.services.lockdown.apply import Plan, make_plan, may_run, run_plan
from app.services.lockdown.inspect import CannotSee, Report, inspect_server
from app.services.lockdown.setup import trust_range
from app.services.operations.admin_log import log_admin
from app.services.practice.server_setup import PbsRootApi, ProxmoxRootApi, SetupError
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


def teams_backup_api(saved) -> PbsRootApi:
    """Seam for tests: the backup server, as the login that manages the teams' sections."""
    return PbsRootApi(api_url_for(saved.server, saved.port), saved.fingerprint, saved.teams_username,
                      fernet_decrypt(saved.teams_secret_encrypted))


def trust_over_ssh(host: str, password: str, ssh_fingerprint: str) -> None:
    """Seam for tests: as root over SSH, once, to the host key the admin confirmed."""
    shell = SshShell(host, 22, "root", password, ssh_fingerprint)
    try:
        trust_range(shell)
    finally:
        shell.close()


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


def _last_done(db: Session, kind: str) -> dict[str, datetime]:
    """Server name -> when this last worked, from the admin log."""
    return dict(db.query(AdminEvent.server, func.max(AdminEvent.at))
                .filter(AdminEvent.kind == kind, AdminEvent.ok.is_(True)).group_by(AdminEvent.server).all())


def _next_step(*, locked_at: Optional[datetime], one_login: bool, one_login_at: Optional[datetime],
               has_team: bool, backups_ready_at: Optional[datetime] = None) -> str:
    """What the page's button for this server does next. The students' accounts
    depend on one login, so changing that after lockdown means locking down again."""
    if locked_at is None:
        return "set_up"
    if one_login_at is not None and one_login_at > locked_at:
        return "lock_again"
    if backups_ready_at is not None and backups_ready_at > locked_at:
        return "back_up"             # locked before the backup server was ready for it
    if not has_team:
        return "team"
    return "ready" if one_login else "one_login"


@router.get("/servers", dependencies=[Depends(_platform_admin)])
def list_team_servers(db: Session = Depends(get_db)):
    rows = _team_servers(db).order_by(RangeAsset.name).all()
    one_login = {asset_id for (asset_id,) in db.query(ProxmoxSignin.asset_id)}
    locked_at, changed_at = _last_done(db, "server.lockdown"), _last_done(db, "server.one_login")
    saved = backup_server(db)
    backups_ready_at = (_last_done(db, TEAMS_READY).get(saved.server)
                        if saved is not None and saved.teams_secret_encrypted else None)
    out = []
    for asset, team in rows:
        node = _saved_node(db, asset)
        out.append({"asset_id": str(asset.id), "name": asset.name, "address": host_of(asset.mgmt_address),
                    "team_name": team.name if team else None, "saved_login": node.username if node else None,
                    "one_login": asset.id in one_login,
                    "next": _next_step(locked_at=locked_at.get(asset.name), one_login=asset.id in one_login,
                                       one_login_at=changed_at.get(asset.name), has_team=team is not None,
                                       backups_ready_at=backups_ready_at)})
    return out


def backups_for(db: Session, host: str, asset: Optional[RangeAsset] = None) -> Optional[TeamBackups]:
    """The backup server for the team server at this address, or None when ForgeRange
    can't connect one to it. Without the asset it is only good for making a plan."""
    saved = backup_server(db)
    if saved is None or not saved.teams_secret_encrypted:
        return None
    return TeamBackups(server=saved.server, port=saved.port, datastore=saved.datastore,
                       fingerprint=saved.fingerprint, address=host, name=asset.name if asset else "",
                       key=str(asset.id)[:8] if asset else "", open=lambda: teams_backup_api(saved))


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
                              login=login, backups=backups_for(db, host, asset))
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
    backups = backups_for(db, host, asset)
    players = _players(db, team)

    def log(ok: bool, detail: str) -> None:
        log_admin(db, actor_id=getattr(user, "id", None), kind="server.lockdown", server=asset.name,
                  target=team.name if team else None, ok=ok, detail=detail)
        db.commit()

    try:
        api = typed_write_api(host, _same_certificate(host, body.fingerprint), body.username, body.password)
        seen = inspect_server(ReadOnly(api.get), team_users=players, own_logins=own, login=body.username,
                              backups=backups)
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

    result = run_plan(api, plan, seen.report.node, backups)
    log(not result.failed, f"Lockdown as {body.username}: {len(result.done)} of {len(plan.steps)} changes made"
                           + (f". Stopped at: {result.failed}" if result.failed else ""))
    after = None
    try:
        after = _report_out(inspect_server(ReadOnly(api.get), team_users=players, own_logins=own,
                                           login=body.username, backups=backups).report)
    except Exception:  # noqa: BLE001 - the passwords below must still reach the admin
        pass
    response.headers["Cache-Control"] = "no-store"
    return {**asdict(result), "report": after}


# -- one login ----------------------------------------------------------------


class SigninIn(BaseModel):
    username: str = "root@pam"
    password: str = Field(min_length=1, repr=False)
    fingerprint: str
    # Confirmed SSH host key: when the server doesn't trust the range yet, fix that over SSH.
    ssh_fingerprint: Optional[str] = None
    site: str = ""                   # how browsers reach ForgeRange: https://HOST (only to turn on)


def _site(text: str) -> str:
    """https://HOST or https://HOST:PORT. Proxmox and every student's browser use it."""
    parts = urlsplit(text)
    if parts.scheme != "https" or not parts.hostname or text != f"https://{parts.netloc}" or "@" in parts.netloc:
        raise HTTPException(status_code=422, detail="One login needs ForgeRange on HTTPS. "
                                                    "Open this page at its https:// address and try again.")
    return text


def _staff_api(db: Session, asset: RangeAsset, team: Optional[Team], host: str, body: SigninIn):
    try:
        confirmed = _same_certificate(host, body.fingerprint)
        api = typed_write_api(host, confirmed, body.username, body.password)
        seen = inspect_server(ReadOnly(api.get), team_users=_players(db, team), login=body.username)
    except (CannotSee, SetupError) as e:
        raise HTTPException(status_code=422, detail=str(e)[:300])
    if not may_run(seen, body.username):
        raise HTTPException(status_code=422, detail=f"{body.username} is not a staff account on this server.")
    return api, confirmed


@router.post("/servers/{asset_id}/one-login")
def turn_on_one_login(asset_id: UUID, body: SigninIn, db: Session = Depends(get_db), user=Depends(_platform_admin)):
    """Let students sign in to this server through ForgeRange. Tested from the
    server before it counts as on; when the test fails, it is taken off again."""
    asset, team, host = _server(db, asset_id)
    site = _site(body.site)
    api, confirmed = _staff_api(db, asset, team, host, body)
    row, secret = proxmox_signin.turn_on(db, asset_id=asset.id, site=site, fingerprint=confirmed,
                                         origin=api_url_for(host).removesuffix("/api2/json"))
    db.commit()                      # Proxmox reads it back during the test, in a request of its own
    error = ""
    try:
        proxmox_signin.write_realm(api, row, secret)
        try:
            proxmox_signin.test_realm(api, row)
        except Exception:  # noqa: BLE001 - most often the certificate: fix that and test again
            if not body.ssh_fingerprint or body.username != "root@pam":
                raise
            trust_over_ssh(host, body.password, body.ssh_fingerprint)
            proxmox_signin.test_realm(api, row)
    except Exception as e:  # noqa: BLE001 - any failure means off, with the reason
        error = str(e).replace(secret, "(secret)")[:300]
        try:
            proxmox_signin.remove_realm(api)
        except Exception:  # noqa: BLE001
            error += " The realm forgerange could not be removed: do it under Datacenter > Permissions > Realms."
        db.delete(row)
    log_admin(db, actor_id=getattr(user, "id", None), kind="server.one_login", server=asset.name,
              target=team.name if team else None, ok=not error, detail=f"Turn on one login: {error or 'on'}")
    db.commit()
    trust = f"http://{urlsplit(site).hostname}/trust/root_ca.crt"
    file = "/usr/local/share/ca-certificates/range-root.crt"
    return {"on": not error, "error": error,
            "command": f"curl -fsSo {file} {trust} && update-ca-certificates && "
                       f"openssl x509 -noout -fingerprint -sha256 -in {file}" if error else ""}


@router.post("/servers/{asset_id}/one-login/off")
def turn_off_one_login(asset_id: UUID, body: SigninIn, db: Session = Depends(get_db), user=Depends(_platform_admin)):
    asset, team, host = _server(db, asset_id)
    api, _ = _staff_api(db, asset, team, host, body)
    try:
        proxmox_signin.remove_realm(api)
    except SetupError as e:
        raise HTTPException(status_code=502, detail=str(e)[:300])
    row = db.get(ProxmoxSignin, asset.id)
    if row is not None:
        db.delete(row)
    log_admin(db, actor_id=getattr(user, "id", None), kind="server.one_login", server=asset.name,
              target=team.name if team else None, ok=True, detail="Turn off one login")
    db.commit()
    return {"on": False, "error": "", "command": ""}
