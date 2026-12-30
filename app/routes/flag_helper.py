# app/routes/flag_helper.py
#
# The flag helper on a team's Proxmox server (app/services/flag_files.py).
#
#   work, report   called by the helper, with its own key. No session.
#   box-flags, box-key   called by a registered box itself (dw-flags, dw-register):
#                  the backup way, app/services/box_flags.py
#   install        Admin -> Proxmox: puts the helper on a server over SSH, with
#                  root's password typed for it. The password is never kept.

from __future__ import annotations

import json
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.db import get_db
from app.models.objective import BoxKey, FlagHelper
from app.routes import team_proxmox as servers
from app.services import box_flags, flag_files as svc
from app.services.infra.core_build import BuildError, SshShell
from app.services.lockdown import setup
from app.services.operations.admin_log import log_admin
from app.services.practice.server_setup import SetupError

router = APIRouter(tags=["Flag helper"])


# -- the helper's own calls ----------------------------------------------------

class GuestIn(BaseModel):
    vmid: int
    kind: str = Field("", max_length=10)
    name: str = Field("", max_length=120)
    status: str = Field("", max_length=20)
    pool: str = Field("", max_length=120)
    template: bool = False


class WorkIn(BaseModel):
    version: int = Field(ge=0, le=100000)
    guests: list[GuestIn] = Field(max_length=2000)


class FoundIn(BaseModel):
    id: UUID                                    # the objective
    flag_id: UUID
    problem: Literal["", "off", "gone", "no_agent", "failed"] = ""
    detail: str = Field("", max_length=300)
    found: str = Field("", max_length=200)      # before: the text, or missing, link, other
    written: bool = False                       # it was read back right
    rights_changed: bool = False
    # Which box it is, the way dw-register says it.
    machine_id: str = Field("", max_length=64)
    hostname: str = Field("", max_length=63)


class ReportIn(BaseModel):
    flags: list[FoundIn] = Field(max_length=2000)


def _bearer(request: Request) -> str:
    scheme, _, token = request.headers.get("Authorization", "").partition(" ")
    return token.strip() if scheme == "Bearer" else ""


def _helper(request: Request, db: Session = Depends(get_db)) -> FlagHelper:
    token = _bearer(request)
    row = svc.helper_for(db, token) if token else None
    if row is None:
        raise HTTPException(status_code=401, detail="Unknown flag helper")
    return row


@router.post("/api/flag-helper/work")
def work(body: WorkIn, helper: FlagHelper = Depends(_helper), db: Session = Depends(get_db)):
    flags = svc.work(db, helper, body.version, [g.model_dump() for g in body.guests])
    db.commit()
    return {"wait": svc.WAIT_S, "flags": flags}


@router.post("/api/flag-helper/report")
def report(body: ReportIn, helper: FlagHelper = Depends(_helper), db: Session = Depends(get_db)):
    svc.report(db, helper, body.flags)
    db.commit()
    return {"ok": True}


# -- a registered box's own calls ----------------------------------------------

class BoxIn(BaseModel):
    machine_id: str = Field(min_length=8, max_length=64)
    hostname: str = Field(min_length=1, max_length=63)


def _https_only(request: Request) -> None:
    if request.url.scheme != "https":
        raise HTTPException(status_code=403, detail="Keys and flags only travel over HTTPS.")


@router.post("/api/box-key", dependencies=[Depends(_https_only)])
def box_key(body: BoxIn, request: Request, db: Session = Depends(get_db)):
    """dw-register asks for the box's key, showing the one it has if it has one."""
    try:
        asset, token = box_flags.new_key(db, body, _bearer(request))
    except box_flags.KeyRefused as e:
        raise HTTPException(status_code=403, detail=str(e))
    log_admin(db, actor_id=None, kind="range.box_key", target=asset.name,
              detail=f"New flag key, asked from {request.client.host if request.client else 'unknown'}")
    db.commit()
    return {"token": token}


def _box(request: Request, db: Session = Depends(get_db)) -> BoxKey:
    token = _bearer(request)
    row = box_flags.key_for(db, token) if token else None
    if row is None:
        raise HTTPException(status_code=401, detail="Unknown box")
    return row


@router.post("/api/box-flags/work", dependencies=[Depends(_https_only)])
def box_work(key: BoxKey = Depends(_box), db: Session = Depends(get_db)):
    answer = box_flags.work(db, key)
    db.commit()
    return answer


@router.post("/api/box-flags/report", dependencies=[Depends(_https_only)])
def box_report(body: ReportIn, key: BoxKey = Depends(_box), db: Session = Depends(get_db)):
    box_flags.report(db, key, body.flags)
    db.commit()
    return {"ok": True}


# -- putting it on a server ----------------------------------------------------

class InstallIn(BaseModel):
    password: str = Field(min_length=1, repr=False)
    ssh_fingerprint: str                        # the host key the admin confirmed
    site: str                                   # https://HOST, as this server reaches ForgeRange


def make_shell(host: str, password: str, ssh_fingerprint: str):
    """Seam for tests."""
    return SshShell(host, 22, "root", password, ssh_fingerprint)


@router.post("/api/team-proxmox/servers/{asset_id}/flag-helper")
def install(asset_id: UUID, body: InstallIn, db: Session = Depends(get_db),
            user=Depends(servers._platform_admin)):
    """Install or update it, and try it once before it counts as installed."""
    asset, team, host = servers._server(db, asset_id)
    site = servers._site(body.site)
    error = ""
    try:
        shell = make_shell(host, body.password, body.ssh_fingerprint)
    except (BuildError, OSError) as e:
        raise HTTPException(status_code=422, detail=f"Could not log in over SSH: {e}"[:300])
    try:
        if setup.ROOT_CERTIFICATE.exists():
            setup.trust_range(shell)
        token = svc.new_token(db, asset.id)
        db.commit()                             # the try below calls ForgeRange in a request of its own
        error = svc.install(shell, json.dumps({"url": site, "token": token}))
    except (SetupError, OSError) as e:
        error = str(e)[:300]
    finally:
        shell.close()
    log_admin(db, actor_id=getattr(user, "id", None), kind="server.flag_helper", server=asset.name,
              target=team.name if team else None, ok=not error, detail=f"Install the flag helper: {error or 'done'}")
    db.commit()
    return {"installed": not error, "error": error}
