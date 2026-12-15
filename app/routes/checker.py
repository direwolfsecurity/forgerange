# app/routes/checker.py
#
# The range service checker from ForgeRange. Platform admin only.
#
#   GET  /api/checker            set up? status, clock, the latest board
#   POST /api/checker/services   send one path's services (+ each team's marker) to the checker
#   POST /api/checker/clock      start or pause the scoring rounds  {"running": bool, "round_minutes"?: int}
#   POST /api/checker/rounds     run one round now (even when paused)
#   GET  /api/checker/rounds/latest   the latest round, every check's line
#
# Scoring (points, weights, red deductions) is not here yet: the checker
# reports levels reached, and the defense event will turn them into points.
# Every change goes in the admin log with who asked.

import re
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.core.policies import assert_platform_admin
from app.core.security import get_current_user
from app.db import get_db
from app.routes.paths import path_services
from app.services import checker_feed
from app.services.operations.admin_log import log_admin

router = APIRouter(prefix="/api/checker", tags=["Service checker"])

# What the checker accepts as a team name (assets/white/checker/checker.py NAME_RE).
TEAM_NAME_OK = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 ._-]{0,63}$")


def _platform_admin(user=Depends(get_current_user)):
    assert_platform_admin(user)
    return user


def _who(user) -> str:
    return getattr(user, "username", None) or getattr(user, "email", None) or "admin"


def _fail(err: checker_feed.CheckerError):
    raise HTTPException(status_code=err.status, detail=str(err))


class ServicesIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    path_id: UUID
    class_id: Optional[UUID] = None


class ClockIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    running: bool
    round_minutes: Optional[int] = Field(default=None, ge=1, le=1440)


def build_services(db: Session, path_id: UUID, class_id: Optional[UUID], user) -> tuple[dict, list[str]]:
    """The checker's service list for one path: the same answer as
    GET /api/paths/{id}/services, plus markers. Teams whose name the checker
    can't take (or a second team with the same name) are left out and named."""
    answer = path_services(path_id, class_id, db, user).model_dump(mode="json")
    keep, left_out, seen = [], [], set()
    for team in answer["teams"]:
        name = team["name"]
        if not TEAM_NAME_OK.match(name) or name in seen:
            left_out.append(name)
            continue
        seen.add(name)
        keep.append(team)
    answer["teams"] = keep
    return checker_feed.with_markers(db, answer), left_out


@router.get("")
def checker_overview(_user=Depends(_platform_admin)):
    return checker_feed.overview()


@router.post("/services")
def send_services(body: ServicesIn, db: Session = Depends(get_db), user=Depends(_platform_admin)):
    services, left_out = build_services(db, body.path_id, body.class_id, user)
    try:
        result = checker_feed.call("POST", "/v1/services", services)
    except checker_feed.CheckerError as err:
        log_admin(db, actor_id=getattr(user, "id", None), kind="checker.services", server="checker",
                  ok=False, detail=str(err))
        db.commit()
        _fail(err)
    markers = sum(1 for t in services["teams"] if t["vars"].get("marker"))
    detail = f"Sent {result['services']} services for {result['teams']} teams ({markers} with a marker)"
    if left_out:
        detail += "; left out: " + ", ".join(left_out)
    log_admin(db, actor_id=getattr(user, "id", None), kind="checker.services", server="checker",
              target=services.get("path_key"), detail=detail)
    db.commit()
    return {"teams": result["teams"], "services": result["services"], "markers": markers, "left_out": left_out}


@router.post("/clock")
def set_clock(body: ClockIn, db: Session = Depends(get_db), user=Depends(_platform_admin)):
    payload: dict = {"running": body.running}
    if body.round_minutes is not None:
        payload["round_minutes"] = body.round_minutes
    try:
        clock = checker_feed.call("POST", "/v1/clock", payload)
    except checker_feed.CheckerError as err:
        _fail(err)
    log_admin(db, actor_id=getattr(user, "id", None), kind="checker.clock", server="checker",
              detail=("Started rounds every %s min" % clock["round_minutes"]) if clock["running"] else "Paused rounds")
    db.commit()
    return clock


@router.post("/rounds")
def run_round(db: Session = Depends(get_db), user=Depends(_platform_admin)):
    try:
        data = checker_feed.call("POST", "/v1/rounds", timeout=120)
    except checker_feed.CheckerError as err:
        _fail(err)
    log_admin(db, actor_id=getattr(user, "id", None), kind="checker.round", server="checker",
              detail=f"Ran round {data['round']} by hand ({len(data['results'])} checks)")
    db.commit()
    return {"round": data["round"], "results": len(data["results"])}


@router.get("/rounds/latest")
def latest_round(_user=Depends(_platform_admin)):
    try:
        return checker_feed.call("GET", "/v1/rounds/latest")
    except checker_feed.CheckerError as err:
        _fail(err)
