# app/routes/range_tools.py
#
# Oxidized and Ansible from ForgeRange. Platform admin only.
#
#   GET  /api/range/sync              what would be sent, what was sent last, what the backup server did
#   POST /api/range/sync              send the device and team list now (it also goes on its own)
#   GET  /api/range/ansible           rangeplay's playbooks, devices and groups
#   GET  /api/range/ansible/runs      the last runs
#   POST /api/range/ansible/runs      start a rangeplay change (a dry run unless go is true)
#   GET  /api/range/ansible/runs/{id} one run and its output (?offset=N for only what is new)
#
# The browser never talks to the backup server: ForgeRange does, with its
# token (FORGERANGE_OXIDIZED_URL / _TOKEN, scope "control"). Every change
# started here goes in the admin log with who asked.

import re
from typing import Literal, Optional

import httpx
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy.orm import Session

from app.core.policies import assert_can_operate_range
from app.core.security import get_current_user
from app.db import get_db
from app.services import range_feed
from app.services.operations.admin_log import log_admin

router = APIRouter(prefix="/api/range", tags=["Range"])

RUN_ID = re.compile(r"^\d{8}T\d{12}-[0-9a-f]{8}$")
LIMIT_OK = re.compile(r"^[A-Za-z0-9_*!][A-Za-z0-9_.:*!&-]{0,199}$")
VAR_NAME_OK = re.compile(r"^dw_[a-z0-9_]{1,40}$")


def _platform_admin(user=Depends(get_current_user)):
    assert_can_operate_range(user)
    return user


def who(user) -> str:
    return getattr(user, "username", None) or getattr(user, "email", None) or "admin"


def _need_backup_server() -> None:
    if not range_feed.configured():
        raise HTTPException(
            status_code=409,
            detail="No backup server is set. Put FORGERANGE_OXIDIZED_URL and FORGERANGE_OXIDIZED_TOKEN "
                   "(scope control) in ForgeRange's .env and restart it.",
        )


def _call(method: str, path: str, body: Optional[dict] = None, timeout: float = 10) -> dict:
    """One call to the backup server. Turns its errors into plain 502s."""
    _need_backup_server()
    try:
        reply = httpx.request(method, range_feed._url(path), json=body, headers=range_feed._headers(),
                              timeout=timeout)
    except httpx.HTTPError:
        raise HTTPException(status_code=502, detail="The backup server is not answering")
    if reply.status_code == 422:
        try:
            detail = reply.json().get("error")
        except ValueError:
            detail = None
        raise HTTPException(status_code=422, detail=detail or "The backup server refused the request")
    if reply.status_code == 404 and path.startswith("/v1/ansible/runs/"):
        raise HTTPException(status_code=404, detail="No such run")
    if reply.status_code not in (200, 202):
        why = range_feed.explain(reply)
        raise HTTPException(status_code=502, detail=why[:1].upper() + why[1:])
    try:
        return reply.json()
    except ValueError:
        raise HTTPException(status_code=502, detail="The backup server sent something that is not JSON")


# ------------------------------------------------------------ the device list

@router.get("/sync")
def sync_state(db: Session = Depends(get_db), _user=Depends(_platform_admin)):
    feed = range_feed.build_feed(db)
    return {
        "configured": range_feed.configured(),
        "devices": feed["devices"],
        "teams": feed["teams"],
        "left_out": feed["left_out"],
        "last_send": range_feed.last_send() or None,
        "server": range_feed.server_state(),
    }


@router.post("/sync")
def sync_now(db: Session = Depends(get_db), user=Depends(_platform_admin)):
    _need_backup_server()
    result = range_feed.send_inventory(db, who(user))
    log_admin(db, actor_id=getattr(user, "id", None), kind="range.sync", server="oxidized",
              ok=result["ok"], detail=(f"Sent {result['devices']} devices and {result['teams']} team seats"
                                       if result["ok"] else result["error"] or "Not sent"))
    db.commit()
    return result


# ------------------------------------------------------------ Ansible (rangeplay)

class RunIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: Literal["run", "lines", "show"] = "run"
    limit: str = Field(..., max_length=200)
    playbook: Optional[str] = Field(None, pattern=r"^[a-z0-9][a-z0-9_-]{0,40}$")
    vars: dict[str, str] = Field(default_factory=dict, max_length=20)
    lines: list[str] = Field(default_factory=list, max_length=50)
    parents: str = Field("", max_length=300)
    command: str = Field("", max_length=300)
    go: bool = False

    @field_validator("limit")
    @classmethod
    def _limit(cls, v: str) -> str:
        v = v.strip()
        if not LIMIT_OK.match(v):
            raise ValueError("device or group names with : between them (example: seat_101:core)")
        return v

    @field_validator("vars")
    @classmethod
    def _vars(cls, v: dict) -> dict:
        for key, value in v.items():
            if not VAR_NAME_OK.match(key):
                raise ValueError(f"variable names start with dw_ (got {key[:40]})")
            if "\n" in value or len(value) > 300:
                raise ValueError(f"{key}: one line, up to 300 characters")
        return v

    @field_validator("lines")
    @classmethod
    def _lines(cls, v: list[str]) -> list[str]:
        out = [line.strip() for line in v if line.strip()]
        for line in out:
            if "\n" in line or len(line) > 300:
                raise ValueError("each config line is one line, up to 300 characters")
        return out


def _run_body(body: RunIn) -> dict:
    if body.action == "run":
        if not body.playbook:
            raise HTTPException(status_code=422, detail="Pick a playbook")
        return {"action": "run", "playbook": body.playbook, "limit": body.limit, "vars": body.vars, "go": body.go}
    if body.action == "lines":
        if not body.lines:
            raise HTTPException(status_code=422, detail="Give at least one config line")
        return {"action": "lines", "limit": body.limit, "lines": body.lines, "parents": body.parents.strip(),
                "go": body.go}
    if not body.command.strip().startswith("show "):
        raise HTTPException(status_code=422, detail='Only "show ..." commands here')
    return {"action": "show", "limit": body.limit, "command": body.command.strip()}


def _describe(body: dict) -> str:
    mode = "show" if body["action"] == "show" else ("GO" if body.get("go") else "dry run")
    what = {"run": body.get("playbook"), "lines": f"{len(body.get('lines', []))} config line(s)",
            "show": body.get("command")}[body["action"]]
    return f"{mode}: {what} on {body['limit']}"


@router.get("/ansible")
def ansible_state(_user=Depends(_platform_admin)):
    return _call("GET", "/v1/ansible")


@router.get("/ansible/runs")
def ansible_runs(_user=Depends(_platform_admin)):
    return _call("GET", "/v1/ansible/runs")


@router.post("/ansible/runs", status_code=202)
def start_run(body: RunIn, db: Session = Depends(get_db), user=Depends(_platform_admin)):
    payload = _run_body(body)
    payload["for"] = who(user)
    answer = _call("POST", "/v1/ansible/runs", payload)
    log_admin(db, actor_id=getattr(user, "id", None), kind="range.ansible", server="oxidized",
              target=body.limit, detail=f"rangeplay {_describe(payload)} (run {answer.get('id')})")
    db.commit()
    return answer


@router.get("/ansible/runs/{run_id}")
def ansible_run(run_id: str, offset: int = 0, _user=Depends(_platform_admin)):
    if not RUN_ID.match(run_id):
        raise HTTPException(status_code=404, detail="No such run")
    return _call("GET", f"/v1/ansible/runs/{run_id}?offset={max(0, offset)}")
