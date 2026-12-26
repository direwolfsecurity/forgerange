# app/routes/practice_servers.py
#
# Admin -> Proxmox -> Set up a practice server: the root password is typed
# once, ForgeRange sets the server up over the Proxmox API
# (app/services/practice/server_setup.py) and saves it as a practice node
# with its own API token. Plus the backup server that carries the lab
# templates from one practice server to the next.
#
# A setup runs in a thread of this process and its progress lives in memory
# (the backend runs as one process). The root password is only ever in that
# thread's memory: never in the database, a file, a log or a reply.

from __future__ import annotations

import ipaddress
import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.services.range_autoadd import record_backup_server, record_proxmox_server
from app.core.policies import assert_platform_admin
from app.core.security import fernet_decrypt, fernet_encrypt, get_current_user
from app.db import SessionLocal, get_db
from app.models import ProxmoxNode, User
from app.models.practice import PracticeBackupServer, PracticeRun
from app.models.range_asset import RangeAsset
from app.services.lockdown import backups as team_backups
from app.services.operations.admin_log import log_admin
from app.services.practice.server_setup import (
    PBS_TOKEN_ID, TOKEN_ID, BackupServer, NewDatastore, PbsRootApi, PbsTokenApi, PracticeServerSetup, ProxmoxRootApi,
    SetupError, SetupOptions, connect_backup_server, inspect_backup_server,
)
from runtime.proxmox_tls import fetch_fingerprint, normalize_fingerprint

router = APIRouter(prefix="/api/practice-servers", tags=["Proxmox"])

PROXMOX_PORT = 8006


def _platform_admin(user=Depends(get_current_user)):
    assert_platform_admin(user)
    return user


def presented_fingerprint(host: str, port: int) -> str:
    """Seam for tests: the certificate the server presents right now."""
    return fetch_fingerprint(host, port)


def make_root_api(api_url: str, fingerprint: str, username: str, password: str):
    """Seam for tests: log in as root (or another admin) over the pinned connection."""
    return ProxmoxRootApi(api_url, fingerprint, username, password)


def make_pbs_api(api_url: str, fingerprint: str, username: str, password: str):
    """Seam for tests: log in to the backup server as root over the pinned connection."""
    return PbsRootApi(api_url, fingerprint, username, password)


def start_thread(target, args, name: str) -> None:
    """Seam for tests: run a setup in the background."""
    threading.Thread(target=target, args=args, daemon=True, name=name).start()


def _host(text: str) -> str:
    host = text.strip()
    try:
        ipaddress.ip_address(host)
    except ValueError:
        raise HTTPException(status_code=422, detail="Give the server's IP address")
    return host


def saved_pbs_api(saved: PracticeBackupServer) -> PbsTokenApi:
    """Seam for tests: the backup server, as the token ForgeRange saved. For reading."""
    return PbsTokenApi(api_url_for(saved.server, saved.port), saved.fingerprint, saved.username,
                       fernet_decrypt(saved.secret_encrypted))


def api_url_for(host: str, port: int = PROXMOX_PORT) -> str:
    shown = f"[{host}]" if ":" in host else host
    return f"https://{shown}:{port}/api2/json"


# -- certificate ------------------------------------------------------------------


class FingerprintIn(BaseModel):
    ip: str
    port: int = Field(PROXMOX_PORT, ge=1, le=65535)


@router.post("/fingerprint", dependencies=[Depends(_platform_admin)])
def read_fingerprint(body: FingerprintIn):
    """Step 1: the certificate the server presents, to compare with the Proxmox
    page (the node -> System -> Certificates) before the password is sent."""
    host = _host(body.ip)
    try:
        return {"fingerprint": presented_fingerprint(host, body.port), "api_url": api_url_for(host, body.port)}
    except Exception as e:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=f"Could not reach {host}:{body.port} ({e.__class__.__name__})")


# -- setup jobs -------------------------------------------------------------------


@dataclass
class SetupJob:
    id: str
    ip: str
    state: str = "running"            # running | done | failed
    lines: list[str] = field(default_factory=list)
    error: Optional[str] = None
    node_id: Optional[str] = None
    templates: dict = field(default_factory=dict)
    started_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    actor_id: Optional[uuid.UUID] = None   # who started it, for the admin log
    name: Optional[str] = None


JOBS: dict[str, SetupJob] = {}
JOBS_LOCK = threading.Lock()


class SetupIn(BaseModel):
    ip: str
    name: Optional[str] = None
    username: str = "root@pam"
    password: str = Field(..., min_length=1)
    fingerprint: str
    storage: str = Field("local-lvm", pattern=r"^[A-Za-z0-9_.-]+$")
    bridge_first: int = Field(1001, ge=100, le=9999)
    bridge_count: int = Field(20, ge=1, le=99)
    max_labs: int = Field(7, ge=0, le=99)
    max_starting: int = Field(2, ge=1, le=20)


def backup_server(db: Session) -> PracticeBackupServer | None:
    return db.query(PracticeBackupServer).order_by(PracticeBackupServer.updated_at.desc()).first()


def _save_node(db: Session, body: SetupIn, host: str, fingerprint: str, node_name: str, secret: str) -> ProxmoxNode:
    url = api_url_for(host)
    node = (db.query(ProxmoxNode).filter(ProxmoxNode.api_url == url).first()
            or db.query(ProxmoxNode).filter(ProxmoxNode.ip_address == host).first())
    if node is None:
        node = ProxmoxNode(ip_address=host, api_url=url, username=TOKEN_ID, password_encrypted="")
        db.add(node)
    node.name = (body.name or "").strip() or node.name or node_name
    node.api_url = url
    node.username = TOKEN_ID
    node.password_encrypted = fernet_encrypt(secret)
    node.tls_fingerprint = fingerprint
    node.status = "online"
    node.practice_labs = True
    node.role = "practice"
    node.practice_pool = "practice"
    node.practice_bridge_first = body.bridge_first
    node.practice_bridge_count = body.bridge_count
    node.practice_max_labs = body.max_labs
    node.practice_max_starting = body.max_starting
    db.flush()
    return node


def run_setup(job: SetupJob, body: SetupIn, host: str, fingerprint: str, backup: BackupServer | None,
              session_factory=None) -> None:
    session_factory = session_factory or SessionLocal

    def say(text: str) -> None:
        with JOBS_LOCK:
            job.lines.append(text)

    password = body.password
    try:
        say(f"Logging in to {host} as {body.username}")
        api = make_root_api(api_url_for(host), fingerprint, body.username, password)
        password = None
        options = SetupOptions(storage=body.storage, bridge_first=body.bridge_first,
                               bridge_count=body.bridge_count, backup=backup)
        if backup is None:
            say("No backup server is set in ForgeRange: templates are only checked, not copied")
        result = PracticeServerSetup(api, options, say=say).run()
        with session_factory() as db:
            node = _save_node(db, body, host, fingerprint, result.node, result.token_secret)
            # Into the Range inventory too: ForgeRange keeps the one device list.
            record_proxmox_server(db, node, added_by="practice_setup")
            db.commit()
            node_id = str(node.id)
        say("Saved in ForgeRange as a practice server")
        with JOBS_LOCK:
            job.node_id = node_id
            job.templates = {str(k): v for k, v in result.templates.items()}
            job.state = "done"
    except SetupError as e:
        with JOBS_LOCK:
            job.error = str(e)
            job.state = "failed"
    except Exception as e:  # noqa: BLE001 - shown to the admin, never with the password
        with JOBS_LOCK:
            job.error = f"Setup stopped: {e.__class__.__name__}: {str(e)[:300]}"
            job.state = "failed"
    finally:
        password = None
        body.password = ""
        _log_setup(job, session_factory)


def _log_setup(job: SetupJob, session_factory) -> None:
    """One line in the admin log for a finished setup. Never stops the setup."""
    try:
        with session_factory() as db:
            ok = job.state == "done"
            node = db.get(ProxmoxNode, uuid.UUID(job.node_id)) if job.node_id else None
            server = node.name if node is not None else (job.name or job.ip)
            got = ", ".join(f"{k}: {v}" for k, v in sorted(job.templates.items()))
            log_admin(db, actor_id=job.actor_id, kind="server.setup", server=server, target=job.ip, ok=ok,
                      detail=(f"Set up as a practice server. Templates {got}" if ok and got
                              else "Set up as a practice server" if ok else job.error or "Setup failed"))
            db.commit()
    except Exception:  # noqa: BLE001
        pass


@router.post("", status_code=202)
def start_setup(body: SetupIn, db: Session = Depends(get_db), user=Depends(_platform_admin)):
    """Step 2: set the server up. The fingerprint is the one the admin
    confirmed; it must still be the one the server presents."""
    host = _host(body.ip)
    try:
        confirmed = normalize_fingerprint(body.fingerprint)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    try:
        now = presented_fingerprint(host, PROXMOX_PORT)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=f"Could not reach {host} ({e.__class__.__name__})")
    if now != confirmed:
        raise HTTPException(status_code=409, detail="The server now presents a different certificate. Check it again.")
    with JOBS_LOCK:
        if any(j.ip == host and j.state == "running" for j in JOBS.values()):
            raise HTTPException(status_code=409, detail="A setup of this server is already running")

    saved = backup_server(db)
    backup = None
    if saved is not None:
        backup = BackupServer(server=saved.server, port=saved.port, datastore=saved.datastore,
                              username=saved.username, secret=fernet_decrypt(saved.secret_encrypted),
                              fingerprint=saved.fingerprint)
    job = SetupJob(id=uuid.uuid4().hex, ip=host, actor_id=getattr(user, "id", None),
                   name=(body.name or "").strip() or None)
    with JOBS_LOCK:
        JOBS[job.id] = job
    start_thread(run_setup, (job, body, host, confirmed, backup), f"practice-setup-{host}")
    return {"job_id": job.id}


@router.get("/jobs/{job_id}", dependencies=[Depends(_platform_admin)])
def setup_status(job_id: str):
    with JOBS_LOCK:
        job = JOBS.get(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="No such setup (the backend may have restarted)")
        return {"id": job.id, "ip": job.ip, "state": job.state, "lines": list(job.lines), "error": job.error,
                "node_id": job.node_id, "templates": dict(job.templates)}


# -- backup server ------------------------------------------------------------------


class BackupServerIn(BaseModel):
    server: str
    port: int = Field(8007, ge=1, le=65535)
    datastore: str = Field(..., pattern=r"^[A-Za-z0-9_][A-Za-z0-9._-]{0,63}$")
    username: str = Field(..., pattern=r"^[^\s!]+@[^\s!]+![A-Za-z0-9._-]+$")
    secret: Optional[str] = None      # blank on an update keeps the stored one
    fingerprint: str


def _backup_out(saved: PracticeBackupServer | None) -> dict:
    if saved is None:
        return {"configured": False}
    return {"configured": True, "server": saved.server, "port": saved.port, "datastore": saved.datastore,
            "username": saved.username, "fingerprint": saved.fingerprint, "updated_at": saved.updated_at,
            "teams_ready": bool(saved.teams_secret_encrypted)}


@router.get("/backup-server", dependencies=[Depends(_platform_admin)])
def get_backup_server(db: Session = Depends(get_db)):
    """Never returns the secret."""
    return _backup_out(backup_server(db))


@router.get("/backup-server/usage", dependencies=[Depends(_platform_admin)])
def backup_server_usage(db: Session = Depends(get_db)):
    """How full the datastore is, and each team server's newest backup."""
    saved = backup_server(db)
    if saved is None:
        raise HTTPException(status_code=404, detail="No backup server is set")
    try:
        found = team_backups.usage(saved_pbs_api(saved), saved.datastore)
    except SetupError as e:
        raise HTTPException(status_code=502, detail=str(e)[:300])
    # A section's name ends with the start of its server's id (TeamBackups.key).
    names = {str(asset_id)[:8]: name for asset_id, name in db.query(RangeAsset.id, RangeAsset.name)}
    for section in found["sections"]:
        section["server"] = names.get(section["section"][-8:], section["section"])
    return found


@router.put("/backup-server", dependencies=[Depends(_platform_admin)])
def put_backup_server(body: BackupServerIn, db: Session = Depends(get_db)):
    from runtime.proxmox_client import clean_token_secret

    host = _host(body.server)
    try:
        fingerprint = normalize_fingerprint(body.fingerprint)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    saved = backup_server(db)
    secret = clean_token_secret(body.secret or "")
    if saved is None and not secret:
        raise HTTPException(status_code=422, detail="The token secret is needed")
    if saved is None:
        saved = PracticeBackupServer(server=host, port=body.port, datastore=body.datastore, username=body.username,
                                     secret_encrypted=fernet_encrypt(secret), fingerprint=fingerprint)
        db.add(saved)
    else:
        if (saved.server, saved.datastore) != (host, body.datastore):
            saved.teams_username = saved.teams_secret_encrypted = None      # those were for the other one
        saved.server, saved.port, saved.datastore = host, body.port, body.datastore
        saved.username, saved.fingerprint = body.username, fingerprint
        if secret:
            saved.secret_encrypted = fernet_encrypt(secret)
        saved.updated_at = datetime.now(timezone.utc)
    record_backup_server(db, host)
    db.commit()
    return _backup_out(saved)


PBS_PORT = 8007
TEAMS_READY = "backup.teams_ready"


class NewDatastoreIn(BaseModel):
    name: str = Field("forgerange", pattern=r"^[A-Za-z0-9_][A-Za-z0-9._-]{0,31}$")
    kind: Literal["folder", "disk"] = "folder"
    path: Optional[str] = Field(None, pattern=r"^/[A-Za-z0-9._/-]{1,200}$")
    disk: Optional[str] = Field(None, pattern=r"^[A-Za-z0-9._-]{1,64}$")


class BackupLoginIn(BaseModel):
    ip: str
    port: int = Field(PBS_PORT, ge=1, le=65535)
    username: str = "root@pam"
    password: str = Field(..., min_length=1)
    fingerprint: str


class BackupConnectIn(BackupLoginIn):
    datastore: Optional[str] = Field(None, pattern=r"^$|^[A-Za-z0-9_][A-Za-z0-9._-]{0,63}$")
    # Make this datastore first (a folder, or a whole empty disk: that disk is erased).
    create: Optional[NewDatastoreIn] = None


def _pbs_login(body: BackupLoginIn):
    """Check the confirmed certificate, then log in. The password is dropped from the body."""
    host = _host(body.ip)
    try:
        confirmed = normalize_fingerprint(body.fingerprint)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    try:
        now = presented_fingerprint(host, body.port)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=f"Could not reach {host}:{body.port} ({e.__class__.__name__})")
    if now != confirmed:
        raise HTTPException(status_code=409, detail="The server now presents a different certificate. Check it again.")
    password = body.password
    body.password = ""
    try:
        return host, confirmed, make_pbs_api(api_url_for(host, body.port), confirmed, body.username, password)
    except SetupError as e:
        raise HTTPException(status_code=422, detail=str(e))
    finally:
        password = None


@router.post("/backup-server/inspect", dependencies=[Depends(_platform_admin)])
def inspect_backup(body: BackupLoginIn):
    """Look, change nothing: the backup server's datastores and its empty disks,
    so the Connect form can offer to use one or make one."""
    _, _, api = _pbs_login(body)
    try:
        return inspect_backup_server(api)
    except SetupError as e:
        raise HTTPException(status_code=422, detail=str(e))


@router.post("/backup-server/connect")
def connect_backup(body: BackupConnectIn, db: Session = Depends(get_db), user=Depends(_platform_admin)):
    """Connect the backup server with its root password typed once: ForgeRange
    makes its own user and API token there and keeps the secret (and, when
    asked, makes the datastore first). The password is never stored. Step 1 is
    POST /fingerprint with port 8007."""
    host, confirmed, api = _pbs_login(body)
    saved = backup_server(db)
    same_server = saved is not None and saved.server == host
    keep = same_server and saved.username == PBS_TOKEN_ID
    create = NewDatastore(**body.create.model_dump()) if body.create else None
    try:
        result = connect_backup_server(api, datastore=(body.datastore or None), keep_token=keep, create=create)
    except SetupError as e:
        log_admin(db, actor_id=getattr(user, "id", None), kind="backup.connect", server=host, ok=False, detail=str(e))
        db.commit()
        raise HTTPException(status_code=422, detail=str(e))

    if saved is None:
        saved = PracticeBackupServer(server=host, port=body.port, datastore=result.datastore,
                                     username=PBS_TOKEN_ID, secret_encrypted=fernet_encrypt(result.secret or ""),
                                     fingerprint=confirmed)
        db.add(saved)
    else:
        saved.server, saved.port, saved.datastore = host, body.port, result.datastore
        saved.username, saved.fingerprint = PBS_TOKEN_ID, confirmed
        if result.secret:
            saved.secret_encrypted = fernet_encrypt(result.secret)
        saved.updated_at = datetime.now(timezone.utc)
    lines = list(result.lines)
    try:
        password, more = team_backups.prepare_backup_server(
            api, result.datastore, keep_login=same_server and bool(saved.teams_secret_encrypted))
        lines += more + ["Ready for the teams' servers: run Lock down on each to connect it"]
        if password:
            saved.teams_username, saved.teams_secret_encrypted = team_backups.USER, fernet_encrypt(password)
            # From here on the team servers' rows say to lock them down again.
            log_admin(db, actor_id=getattr(user, "id", None), kind=TEAMS_READY, server=host,
                      detail="The backup server is ready for the teams' servers")
    except SetupError as e:
        # The practice templates work without it.
        saved.teams_username = saved.teams_secret_encrypted = None
        lines.append(f"Not ready for the teams' servers yet: {e}")
    log_admin(db, actor_id=getattr(user, "id", None), kind="backup.connect", server=host,
              target=result.datastore, detail=f"Connected, datastore {result.datastore}"
              + (", new token" if result.secret else ""))
    record_backup_server(db, host)
    db.commit()
    practice = db.query(ProxmoxNode).filter(ProxmoxNode.practice_labs.is_(True)).count()
    if practice and result.secret:
        lines.append(f"Run Set up again on your {practice} practice server(s) so they use this backup server's new token")
    return {**_backup_out(saved), "lines": lines, "new_token": bool(result.secret)}


@router.delete("/backup-server")
def delete_backup_server(db: Session = Depends(get_db), user=Depends(_platform_admin)):
    for saved in db.query(PracticeBackupServer).all():
        log_admin(db, actor_id=getattr(user, "id", None), kind="backup.forget", server=saved.server,
                  detail="Forgotten by ForgeRange (nothing changed on the backup server)")
        db.delete(saved)
    db.commit()
    return {"configured": False}


# -- What the practice servers are doing --------------------------------------
#
# Students only ever see "The lab could not start." The real reason is on the
# run (practice_runs.error); this shows it to the teacher, with the lab, the
# student's handle and which server and bridge it was on.

RECENT_HOURS = 12


@router.get("/labs", dependencies=[Depends(_platform_admin)])
def recent_labs(db: Session = Depends(get_db)):
    """Labs that are going now, plus the last RECENT_HOURS hours of finished ones (newest first)."""
    since = datetime.now(timezone.utc) - timedelta(hours=RECENT_HOURS)
    rows = (db.query(PracticeRun, User.username, ProxmoxNode.name)
            .join(User, User.id == PracticeRun.user_id)
            .outerjoin(ProxmoxNode, ProxmoxNode.id == PracticeRun.node_id)
            .filter((PracticeRun.state.in_(("queued", "starting", "running", "stopping")))
                    | (PracticeRun.created_at >= since))
            .order_by(PracticeRun.created_at.desc())
            .limit(100).all())
    return [
        {
            "id": str(run.id), "handle": handle, "lab": run.title, "level": run.level,
            "state": run.state, "failed": run.stop_reason in ("failed", "worker"),
            "server": server, "node_id": str(run.node_id) if run.node_id else None, "bridge": run.bridge,
            "progress": run.progress, "error": run.error,
            "created_at": run.created_at, "ready_at": run.ready_at, "stopped_at": run.stopped_at,
        }
        for run, handle, server in rows
    ]


# -- lab templates on every practice server -------------------------------------------
#
# Labs only run on a server that holds their templates. The Practice lab worker
# copies missing templates through the backup server every 15 minutes
# (runtime/practice_templates.py); this shows where each template is and lets
# the admin start a copy now.


def _pve(node_id):
    from runtime.proxmox_client import ProxmoxClient
    return ProxmoxClient(str(node_id))


def _report_out(report) -> dict:
    servers = sorted({server for where in report.templates.values() for server in where})
    return {
        "servers": servers,
        "templates": [{"name": name, "number": report.numbers.get(name), "where": where}
                      for name, where in sorted(report.templates.items())],
        "backed_up": list(report.backed_up),
        "problems": list(report.problems),
    }


@dataclass
class CopyJob:
    id: str
    state: str = "running"            # running | done | failed | busy
    lines: list[str] = field(default_factory=list)
    result: Optional[dict] = None
    error: Optional[str] = None
    actor_id: Optional[uuid.UUID] = None


COPY_JOBS: dict[str, CopyJob] = {}


def run_copy(job: CopyJob, session_factory=None, pve_factory=None) -> None:
    from runtime.practice_templates import log_template_copy, sync_templates
    session_factory = session_factory or SessionLocal

    def say(text: str) -> None:
        with JOBS_LOCK:
            job.lines.append(text)

    try:
        say("Looking at every practice server and the backup server")
        report = sync_templates(session_factory, pve_factory or _pve, say=say)
        if report is None:
            with JOBS_LOCK:
                job.state = "busy"
                job.error = "A copy is already running (the lab worker starts one every 15 minutes). Try again later."
            return
        log_template_copy(session_factory, report, actor_id=job.actor_id)
        say("Done")
        with JOBS_LOCK:
            job.result = _report_out(report)
            job.state = "done"
    except Exception as e:  # noqa: BLE001
        with JOBS_LOCK:
            job.error = f"The copy stopped: {e.__class__.__name__}: {str(e)[:300]}"
            job.state = "failed"


@router.get("/templates", dependencies=[Depends(_platform_admin)])
def template_overview():
    """Where each template the labs need is, and its fixed VM number. Changes nothing."""
    from runtime.practice_templates import sync_templates
    report = sync_templates(SessionLocal, _pve, copy=False)
    out = _report_out(report)
    with JOBS_LOCK:
        out["copy_job"] = next((j.id for j in COPY_JOBS.values() if j.state == "running"), None)
    return out


@router.post("/templates/copy", status_code=202)
def start_copy(user=Depends(_platform_admin)):
    with JOBS_LOCK:
        running = next((j for j in COPY_JOBS.values() if j.state == "running"), None)
        if running is not None:
            return {"job_id": running.id}
        job = CopyJob(id=uuid.uuid4().hex, actor_id=getattr(user, "id", None))
        COPY_JOBS[job.id] = job
    start_thread(run_copy, (job,), "practice-template-copy")
    return {"job_id": job.id}


@router.get("/templates/copy/{job_id}", dependencies=[Depends(_platform_admin)])
def copy_status(job_id: str):
    with JOBS_LOCK:
        job = COPY_JOBS.get(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="No such copy (the backend may have restarted)")
        return {"id": job.id, "state": job.state, "lines": list(job.lines), "result": job.result,
                "error": job.error}
