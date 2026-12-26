# app/routes/staff_servers.py
#
# Admin -> Proxmox -> Range servers: one login for the servers students have
# nothing to do with. The practice, grey (infrastructure) and red Proxmox
# servers, and the backup server's own page.
#
# It is the same sign-in the teams' servers use (app/services/proxmox_signin.py),
# only for staff: these servers belong to no team, so ForgeRange lets nobody but
# a platform admin through, after typing their password again.
#
# What that gives them:
#   Proxmox servers    every VM and container, no server settings
#   the backup server  see everything and download backups. Not delete them or
#                      change settings. It can't take a group from a sign-in,
#                      so each admin's account is made when one login is turned on.

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import ProxmoxNode, User
from app.models.proxmox_signin import ProxmoxSignin
from app.models.range_asset import RangeAsset
from app.routes import practice_servers
from app.routes import team_proxmox as teams
from app.routes.practice_servers import PROXMOX_PORT, api_url_for, backup_server
from app.services import proxmox_signin
from app.services.lockdown import target
from app.services.operations.admin_log import log_admin
from app.services.phone_codes import STAFF_ROLES
from app.services.practice.server_setup import SetupError
from app.services.range_autoadd import record_backup_server, record_proxmox_server
from app.services.team_equipment import is_platform_admin
from app.services.team_snapshots import _host as host_of
from runtime.proxmox_tls import normalize_fingerprint

router = APIRouter(prefix="/api/staff-servers", tags=["Proxmox"])

BACKUP = "backup"                       # the backup server's id here, and what it is for
REALM = target.SIGNIN_REALM


@dataclass
class Server:
    id: str                             # the node's id, or "backup"
    name: str
    address: Optional[str]
    port: int
    role: str
    record: object                      # the row it comes from


def _servers(db: Session) -> list[Server]:
    # A server that belongs to a team has its one login in the Team servers list.
    given = {host_of(asset.mgmt_address) for asset, _ in teams._team_servers(db) if asset.mgmt_address is not None}
    nodes = db.query(ProxmoxNode).filter(ProxmoxNode.role != "blue").order_by(ProxmoxNode.role, ProxmoxNode.name)
    found = [Server(str(n.id), n.name or str(n.ip_address), host_of(n.ip_address), PROXMOX_PORT, n.role, n)
             for n in nodes if host_of(n.ip_address) not in given]
    saved = backup_server(db)
    if saved is not None:
        found.append(Server(BACKUP, "Backup server", saved.server, saved.port, BACKUP, saved))
    return found


def _asset(db: Session, server: Server) -> Optional[RangeAsset]:
    """Its row in the Range Inventory: one login is kept by that."""
    if server.address is None:
        return None
    # A backup server reached by name has no address in the inventory, only this link.
    return next((a for a in db.query(RangeAsset).all()
                 if (a.mgmt_address is not None and host_of(a.mgmt_address) == server.address)
                 or (server.id == BACKUP and a.added_by == "backup_server" and a.added_ref == server.address)), None)


def _origin(server: Server) -> str:
    return api_url_for(server.address or "", server.port).removesuffix("/api2/json")


def _signin(db: Session, server: Server) -> Optional[ProxmoxSignin]:
    """Its one login, if on. A backup server installed on a Proxmox server shares
    that one's address and inventory row: the port tells whose login it is."""
    asset = _asset(db, server)
    row = db.get(ProxmoxSignin, asset.id) if asset else None
    return row if row is not None and row.origin == _origin(server) else None


def _find(db: Session, server_id: str) -> Server:
    server = next((s for s in _servers(db) if s.id == server_id), None)
    if server is None:
        raise HTTPException(status_code=404, detail="Not one of the range's own servers")
    if server.address is None:
        raise HTTPException(status_code=422, detail=f"{server.name} has no IP address")
    return server


@router.get("", dependencies=[Depends(teams._platform_admin)])
def list_staff_servers(db: Session = Depends(get_db)):
    out = []
    for s in _servers(db):
        asset = _asset(db, s)
        out.append({"id": s.id, "asset_id": str(asset.id) if asset else None, "name": s.name, "address": s.address,
                    "port": s.port, "role": s.role, "one_login": _signin(db, s) is not None})
    return out


def _log_in(server: Server, body: teams.SigninIn):
    """The typed login, only to the certificate the admin confirmed."""
    try:
        confirmed = normalize_fingerprint(body.fingerprint)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    try:
        now = practice_servers.presented_fingerprint(server.address, server.port)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=f"Could not reach {server.address} ({e.__class__.__name__})")
    if now != confirmed:
        raise HTTPException(status_code=409, detail="The server now presents a different certificate. Check it again.")
    make = practice_servers.make_pbs_api if server.id == BACKUP else practice_servers.make_root_api
    try:
        return make(api_url_for(server.address, server.port), confirmed, body.username, body.password), confirmed
    except SetupError as e:
        raise HTTPException(status_code=422, detail=str(e)[:300])


# -- a Proxmox server ---------------------------------------------------------


def write_proxmox(api, row: ProxmoxSignin, secret: str) -> None:
    """The staff group and its rights, then the sign-in. The server's own login
    page keeps starting on the realm it had."""
    if target.STAFF_SIGNIN_GROUP not in {g.get("groupid") for g in api.get("access/groups") or []}:
        api.post("access/groups", {"groupid": target.STAFF_SIGNIN_GROUP,
                                   "comment": "Admins who open this server from ForgeRange"})
    for path, role in target.STAFF_SERVER_GRANTS.items():
        api.put("access/acl", {"path": path, "roles": role, "groups": target.STAFF_SIGNIN_GROUP})
    proxmox_signin.write_realm(api, row, secret, default=False)


# -- the backup server --------------------------------------------------------


def write_backup(datastore: str, admins: list[str]):
    def write(api, row: ProxmoxSignin, secret: str) -> None:
        remove_backup(api)
        api.post("config/access/openid", {"realm": REALM, "issuer-url": row.issuer, "client-id": row.client_id,
                                          "client-key": secret, "scopes": "profile", "autocreate": 0,
                                          "username-claim": "preferred_username", "comment": "ForgeRange (one login)"})
        have = {u.get("userid") for u in api.get("access/users") or []}
        for name in admins:
            user = f"{name}@{REALM}"
            if user not in have:
                api.post("access/users", {"userid": user, "comment": "ForgeRange admin (one login)"})
            api.put("access/acl", {"path": "/", "role": "Audit", "auth-id": user, "propagate": 1})
            api.put("access/acl", {"path": f"/datastore/{datastore}", "role": "DatastoreReader", "auth-id": user,
                                   "propagate": 1})
    return write


def remove_backup(api) -> None:
    if REALM in {r.get("realm") for r in api.get("config/access/openid") or []}:
        api.delete(f"config/access/openid/{REALM}")


# -- on and off ---------------------------------------------------------------


@router.post("/{server_id}/one-login")
def turn_on(server_id: str, body: teams.SigninIn, db: Session = Depends(get_db),
            user=Depends(teams._platform_admin)):
    server = _find(db, server_id)
    site = teams._site(body.site)
    api, confirmed = _log_in(server, body)
    if server.id == BACKUP:
        asset, _ = record_backup_server(db, server.address)
        admins = sorted(u.username for u in db.query(User).filter(User.role.in_(STAFF_ROLES)) if is_platform_admin(u))
        write, remove = write_backup(server.record.datastore, admins), remove_backup
    else:
        version = str((api.get("version") or {}).get("version") or "")
        if not target.takes_self_made(version):
            raise HTTPException(status_code=422, detail=f"This needs Proxmox 8.4 or newer. {server.name} has {version}.")
        asset = _asset(db, server) or record_proxmox_server(db, server.record)[0]
        write, remove = write_proxmox, proxmox_signin.remove_realm
    other = db.get(ProxmoxSignin, asset.id)
    if other is not None and other.origin != _origin(server):
        raise HTTPException(status_code=409, detail=f"Another server at {server.address} has one login on already "
                                                    f"({other.origin}). Only one per address can.")
    row, secret = proxmox_signin.turn_on(db, asset_id=asset.id, site=site, fingerprint=confirmed,
                                         origin=_origin(server))
    db.commit()                      # the server reads it back during the test, in a request of its own
    error = proxmox_signin.turn_on_and_test(db, api, row, secret, write=write, remove=remove)
    _log(db, user, server, not error, f"Turn on one login: {error or 'on'}")
    return {"on": not error, "error": error, "command": teams._trust_command(site) if error else ""}


@router.post("/{server_id}/one-login/off")
def turn_off(server_id: str, body: teams.SigninIn, db: Session = Depends(get_db),
             user=Depends(teams._platform_admin)):
    server = _find(db, server_id)
    api, _ = _log_in(server, body)
    try:
        (remove_backup if server.id == BACKUP else proxmox_signin.remove_realm)(api)
    except SetupError as e:
        raise HTTPException(status_code=502, detail=str(e)[:300])
    row = _signin(db, server)
    if row is not None:
        db.delete(row)
    _log(db, user, server, True, "Turn off one login")
    return {"on": False, "error": "", "command": ""}


def _log(db: Session, user, server: Server, ok: bool, detail: str) -> None:
    log_admin(db, actor_id=getattr(user, "id", None), kind="server.one_login", server=server.name, ok=ok, detail=detail)
    db.commit()
