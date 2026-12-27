# app/routes/core_build.py
#
# Admin -> Proxmox -> "Build the grey core": run the range repo's
# build-core.sh on a Proxmox host with its root password typed once
# (app/services/infra/core_build.py). Platform admin only.
#
#   POST /api/core-builds/host-key   the SSH key the host presents (step 1)
#   POST /api/core-builds/drives     the host's drives, to pick one for rangedata
#   POST /api/core-builds            start a build, or follow one (step 2)
#   GET  /api/core-builds            the builds this backend knows (newest first)
#   GET  /api/core-builds/{id}       one build: its step and its log
#
# Builds are kept in memory, like practice server setups: the backend runs as
# one process. After a restart the build carries on on the host and "Follow a
# build" picks its log up again.

from __future__ import annotations

import ipaddress
import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import requests
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.services import range_feed
from app.services.range_autoadd import belongs_to_another, record_core_box, record_core_host
from app.config import settings
from app.core.policies import assert_platform_admin
from app.core.security import get_current_user
from app.db import SessionLocal
from app.services.infra.core_build import (
    SKIPPABLE, STEPS, BuildError, BuildOptions, CoreBuild, Progress, SshShell, keygen_command, read_host_key,
)
from app.services.operations.admin_log import log_admin

router = APIRouter(prefix="/api/core-builds", tags=["Core build"])

SSH_PORT = 22
MAX_BUNDLE_BYTES = 200 * 1024 * 1024


def _platform_admin(user=Depends(get_current_user)):
    assert_platform_admin(user)
    return user


# -- seams for tests ----------------------------------------------------------------

def presented_host_key(host: str, port: int) -> tuple[str, str]:
    return read_host_key(host, port)


def make_shell(host: str, port: int, username: str, password: str, fingerprint: str):
    return SshShell(host, port, username, password, fingerprint)


def range_bundle() -> bytes:
    """The range repo as a .tar.gz: the file in FORGERANGE_RANGE_BUNDLE, or GitHub."""
    if settings.RANGE_BUNDLE:
        path = Path(settings.RANGE_BUNDLE)
        if not path.is_file():
            raise BuildError(f"FORGERANGE_RANGE_BUNDLE names {path}, which is not a file on the ForgeRange server.")
        return path.read_bytes()
    url = f"https://codeload.github.com/{settings.RANGE_REPO}/tar.gz/refs/{settings.RANGE_REF}"
    try:
        response = requests.get(url, timeout=120, headers={"User-Agent": "ForgeRange core build"})
    except requests.RequestException as e:
        raise BuildError(f"Could not download the range repo ({e.__class__.__name__}). With no internet, put a "
                         ".tar.gz of it on the ForgeRange server and set FORGERANGE_RANGE_BUNDLE.")
    if response.status_code != 200:
        raise BuildError(f"GitHub answered {response.status_code} for {settings.RANGE_REPO} ({settings.RANGE_REF}). "
                         "Is the repo private? Set FORGERANGE_RANGE_REPO or FORGERANGE_RANGE_BUNDLE.")
    if len(response.content) > MAX_BUNDLE_BYTES:
        raise BuildError("The range repo download is too big to be the range repo.")
    return response.content


def start_thread(target, args, name: str) -> None:
    threading.Thread(target=target, args=args, daemon=True, name=name).start()


# -- jobs -----------------------------------------------------------------------------

@dataclass
class BuildJob:
    id: str
    ip: str
    go: bool
    follow_only: bool
    standalone: bool
    drive: Optional[str] = None       # "erase /dev/sdb (serial X) for rangedata", for the admin log
    progress: Progress = field(default_factory=Progress)
    state: str = "running"            # running | done | failed
    error: Optional[str] = None
    started_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    finished_at: Optional[datetime] = None
    actor_id: Optional[uuid.UUID] = None


JOBS: dict[str, BuildJob] = {}
JOBS_LOCK = threading.Lock()


def _host(text: str) -> str:
    host = text.strip()
    try:
        ipaddress.ip_address(host)
    except ValueError:
        raise HTTPException(status_code=422, detail="Give the Proxmox host's IP address")
    return host


class HostKeyIn(BaseModel):
    ip: str
    port: int = Field(SSH_PORT, ge=1, le=65535)


@router.post("/host-key", dependencies=[Depends(_platform_admin)])
def host_key(body: HostKeyIn):
    """Step 1: the SSH key the host presents, to compare on the host itself
    before the password is sent."""
    host = _host(body.ip)
    try:
        key_type, fingerprint = presented_host_key(host, body.port)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=f"Could not reach SSH on {host}:{body.port} ({e.__class__.__name__})")
    return {"type": key_type, "fingerprint": fingerprint, "check_command": keygen_command(key_type)}


class LoginIn(BaseModel):
    ip: str
    port: int = Field(SSH_PORT, ge=1, le=65535)
    username: str = Field("root", pattern=r"^[a-z_][a-z0-9_-]{0,31}$")
    password: str = Field(..., min_length=1)
    fingerprint: str


class BuildIn(LoginIn):
    go: bool = False
    standalone: bool = False
    storage: Optional[str] = Field(None, pattern=r"^[A-Za-z][A-Za-z0-9_.-]{0,63}$")
    data_disk: Optional[str] = None
    erase_disk: Optional[str] = None
    skip: list[str] = Field(default_factory=list)
    container_password: Optional[str] = None
    follow_only: bool = False


def _out(job: BuildJob, lines: bool = True) -> dict:
    p = job.progress
    out = {
        "id": job.id, "ip": job.ip, "go": job.go, "follow_only": job.follow_only, "standalone": job.standalone,
        "state": job.state, "error": job.error, "step": p.step, "steps_done": list(p.steps_done),
        "steps": list(STEPS), "checks_failed": p.checks_failed, "test_mode": p.test_mode, "exit_code": p.exit_code,
        "started_at": job.started_at.isoformat(),
        "finished_at": job.finished_at.isoformat() if job.finished_at else None,
    }
    if lines:
        out["lines"] = list(p.lines)
    return out


def run_build(job: BuildJob, body: BuildIn, host: str, session_factory=None) -> None:
    session_factory = session_factory or SessionLocal
    shell = None
    opts = BuildOptions(go=body.go, standalone=body.standalone, storage=body.storage, skip=list(body.skip),
                        data_disk=body.data_disk or None, erase_disk=body.erase_disk or None,
                        container_password=body.container_password or None, follow_only=body.follow_only)
    body.container_password = None
    try:
        job.progress.lines.append(f"Logging in to {host} as {body.username} over SSH")
        shell = make_shell(host, body.port, body.username, body.password, body.fingerprint)
        body.password = ""
        CoreBuild(shell, opts, job.progress, bundle=range_bundle).run()
        p = job.progress
        with JOBS_LOCK:
            if p.exit_code not in (None, 0):
                job.state = "failed"
                job.error = (f"build-core.sh stopped (exit code {p.exit_code}). The lines above say why and how to "
                             "carry on; fix it, then build again (it reuses what is there).")
            else:
                job.state = "done"
    except BuildError as e:
        with JOBS_LOCK:
            job.state = "failed"
            job.error = str(e)
    except Exception as e:  # noqa: BLE001 - shown to the admin, never with the password
        with JOBS_LOCK:
            job.state = "failed"
            job.error = f"Stopped: {e.__class__.__name__}: {str(e)[:300]}"
    finally:
        body.password = ""
        opts.container_password = None
        if shell is not None:
            try:
                shell.close()
            except Exception:  # noqa: BLE001
                pass
        job.finished_at = datetime.now(timezone.utc)
        _log_build(job, session_factory)
        _record_assets(job, session_factory)


def _record_assets(job: BuildJob, session_factory) -> None:
    """Put the boxes the build made in the Range inventory (and the host they
    run on). A real build only: test mode changes nothing, so it adds nothing.
    Status: verified when every check passed, built when some failed,
    building when the build stopped part way. Never stops anything."""
    p = job.progress
    if p.test_mode or not (job.go or job.follow_only) or not p.assets:
        return
    if job.state == "done" and p.checks_failed == 0:
        status = "verified"
    elif job.state == "done":
        status = "built"
    else:
        status = "building"
    try:
        with session_factory() as db:
            record_core_host(db, job.ip)
            added = 0
            # A test grey next to a live one has the same addresses. Then none of its boxes go in
            # the inventory: not the ones the live grey has rows for, and not the others either,
            # because their addresses would point at the live range.
            live = job.standalone and any(
                belongs_to_another(db, box["ip"], f"{job.ip}/{box['ctid']}") for box in p.assets)
            boxes = [] if live else p.assets
            for box in boxes:
                _, created = record_core_box(db, host=job.ip, box=box, status=status)
                added += int(created)
            db.commit()
        with JOBS_LOCK:
            if live:
                p.lines.append("Range inventory: boxes left out. Another grey has these addresses, so this is a test build")
            else:
                p.lines.append(f"Range inventory: {len(boxes)} box(es) recorded ({added} new), status {status}")
        range_feed.send_soon("core-build")
    except Exception as e:  # noqa: BLE001
        with JOBS_LOCK:
            p.lines.append(f"Range inventory: could not record the boxes ({e.__class__.__name__})")


def _log_build(job: BuildJob, session_factory) -> None:
    """One line in the admin log for a finished build. Never stops anything."""
    if job.follow_only:
        return
    try:
        with session_factory() as db:
            p = job.progress
            if job.state == "done" and p.test_mode:
                detail = "Grey core build, test mode (nothing changed)"
            elif job.state == "done":
                detail = (f"Grey core built, checks failed: {p.checks_failed}" if p.checks_failed
                          else "Grey core built, all checks passed")
            else:
                detail = job.error or "Grey core build failed"
            if job.drive:
                detail = f"{detail} ({job.drive})"
            log_admin(db, actor_id=job.actor_id, kind="core.build", server=job.ip, target=job.ip,
                      ok=job.state == "done", detail=detail)
            db.commit()
    except Exception:  # noqa: BLE001
        pass


def _drive_note(body: BuildIn) -> Optional[str]:
    if not (body.go and body.data_disk):
        return None
    if body.erase_disk:
        return f"told to erase {body.data_disk} (serial {body.erase_disk}) for rangedata"
    return f"told to use the empty drive {body.data_disk} for rangedata"


def _confirmed_key(body: LoginIn, host: str) -> str:
    """The key the host presents now, if it is still the one the admin confirmed."""
    try:
        _, now = presented_host_key(host, body.port)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=f"Could not reach SSH on {host} ({e.__class__.__name__})")
    if now != body.fingerprint.strip():
        raise HTTPException(status_code=409, detail="The host now presents a different SSH key. Check it again.")
    return now


@router.post("/drives", dependencies=[Depends(_platform_admin)])
def drives(body: LoginIn):
    """The host's drives, and whether it has the storage for the mirror's big
    disk already. Changes no drive."""
    host = _host(body.ip)
    key = _confirmed_key(body, host)
    shell = None
    try:
        shell = make_shell(host, body.port, body.username, body.password, key)
        return CoreBuild(shell, BuildOptions(), Progress(), bundle=range_bundle).look_at_drives()
    except BuildError as e:
        raise HTTPException(status_code=502, detail=str(e))
    except Exception as e:  # noqa: BLE001 - never with the password
        raise HTTPException(status_code=502, detail=f"Could not look at {host} ({e.__class__.__name__})")
    finally:
        body.password = ""
        if shell is not None:
            shell.close()


@router.post("", status_code=202)
def start_build(body: BuildIn, user=Depends(_platform_admin)):
    """Step 2: start build-core.sh (or follow one). The key must still be the
    one the admin confirmed."""
    host = _host(body.ip)
    bad = [b for b in body.skip if b not in SKIPPABLE]
    if bad:
        raise HTTPException(status_code=422, detail=f"Can't leave out: {', '.join(bad)}")
    try:
        BuildOptions(data_disk=body.data_disk or None, erase_disk=body.erase_disk or None).check()
    except BuildError as e:
        raise HTTPException(status_code=422, detail=str(e))
    body.fingerprint = _confirmed_key(body, host)
    with JOBS_LOCK:
        if any(j.ip == host and j.state == "running" for j in JOBS.values()):
            raise HTTPException(status_code=409, detail="ForgeRange is already running or following a build on this host")
        job = BuildJob(id=uuid.uuid4().hex, ip=host, go=body.go, follow_only=body.follow_only,
                       standalone=body.standalone, drive=_drive_note(body), actor_id=getattr(user, "id", None))
        JOBS[job.id] = job
    start_thread(run_build, (job, body, host), f"core-build-{host}")
    return {"job_id": job.id}


@router.get("", dependencies=[Depends(_platform_admin)])
def list_builds():
    with JOBS_LOCK:
        jobs = sorted(JOBS.values(), key=lambda j: j.started_at, reverse=True)
        return [_out(j, lines=False) for j in jobs[:20]]


@router.get("/{job_id}", dependencies=[Depends(_platform_admin)])
def build_status(job_id: str):
    with JOBS_LOCK:
        job = JOBS.get(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="No such build here (the backend may have restarted: "
                                                        "use \"Follow a build\")")
        return _out(job)
