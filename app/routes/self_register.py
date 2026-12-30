# app/routes/self_register.py
#
# Servers that register themselves (app/services/self_register.py).
#
#   POST   /api/enroll                         dw-register on the box (no login: the address or a code is the proof)
#   GET    /api/teams/{team_id}/enroll-codes   a team's codes (teams:read)
#   POST   /api/teams/{team_id}/enroll-codes   a new code for the team (teams:write)
#   GET    /api/range/enroll-codes             every code (platform admin)
#   POST   /api/range/enroll-codes/red         a new red cell code (platform admin)
#   DELETE /api/range/enroll-codes/{id}        take a code back (who could make it)
#   GET    /api/range/services                 team x service x address + marker, for the service checker
#
# /api/enroll is the only part a student's server needs. nginx also answers it on
# plain HTTP port 80 (deploy/classroom/install.sh), next to /trust/. With no
# code, the team comes from the address the box connects from (the team's
# company network, through its firewall's NAT). It counts wrong codes per
# address and stops answering after too many.

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session

from app.core.policies import assert_can_operate_range
from app.core.security import get_current_user
from app.db import get_db
from app.models import Team
from app.models.range_asset import RangeAsset
from app.models.self_register import AssetService, EnrollmentCode, TeamMarker
from app.models.team_asset import TeamAsset
from app.schemas.self_register import (
    EnrollCodeIn,
    EnrollCodeOut,
    EnrollIn,
    EnrollOut,
    BeaconIn,
    RedCodeIn,
    TeamServiceOut,
)
from app.services import box_flags, range_feed, red
from app.services.operations.admin_log import log_admin
from app.services.self_register import (
    EnrollError, NoTeamError, make_code, register_box, team_for_address, use_code,
)
from app.services.team_equipment import assert_team_access, is_platform_admin

router = APIRouter(tags=["Self registration"])

# Wrong codes allowed per address in the window, before it gets 429.
MAX_FAILS = 10
FAIL_WINDOW_SECONDS = 600

_fails: dict[str, deque] = defaultdict(deque)
_fails_lock = threading.Lock()


def _too_many_fails(ip: str) -> bool:
    cutoff = time.monotonic() - FAIL_WINDOW_SECONDS
    with _fails_lock:
        q = _fails[ip]
        while q and q[0] < cutoff:
            q.popleft()
        return len(q) >= MAX_FAILS


def _count_fail(ip: str) -> None:
    with _fails_lock:
        _fails[ip].append(time.monotonic())


def reset_fail_counts() -> None:
    """For tests."""
    with _fails_lock:
        _fails.clear()


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _code_out(row: EnrollmentCode, team: Team | None, code: str | None = None) -> EnrollCodeOut:
    out = EnrollCodeOut.model_validate(row)
    out.team_name = team.name if team else None
    out.code = code
    return out


def _team_or_404(db: Session, team_id: UUID) -> Team:
    team = db.get(Team, team_id)
    if team is None:
        raise HTTPException(status_code=404, detail="Team not found")
    return team


# ------------------------------------------------------------ the box

def _stays_with_its_team(db: Session, body: EnrollIn, team: Team | None) -> None:
    if not box_flags.may_register(db, body, team):
        raise HTTPException(status_code=403, detail="This server holds another team's flags in an event, so it can't "
                                                    "change teams now. Ask your teacher.")


@router.post("/api/enroll", response_model=EnrollOut)
def enroll(body: EnrollIn, request: Request, db: Session = Depends(get_db)):
    ip = _client_ip(request)
    if not body.code.strip():
        # No code: the box's own address picks the team (blue only).
        try:
            team = team_for_address(db, ip)
        except NoTeamError as err:
            raise HTTPException(status_code=403, detail=str(err))
        _stays_with_its_team(db, body, team)
        result = register_box(db, "blue", team, body, ip)
    else:
        if _too_many_fails(ip):
            raise HTTPException(status_code=429, detail="Too many wrong codes. Wait ten minutes.")
        try:
            code = use_code(db, body.code)
        except EnrollError as err:
            # use_code changed nothing; nothing to undo.
            _count_fail(ip)
            raise HTTPException(status_code=403, detail=str(err))
        team = db.get(Team, code.team_id) if code.team_id else None
        _stays_with_its_team(db, body, team)
        result = register_box(db, code.side, team, body, ip)
    log_admin(
        db,
        actor_id=None,
        kind="range.self_register",
        target=result["asset_name"],
        detail=f"{result['side']} {result['team'] or ''} from {ip} ({body.package} {body.package_version})".strip(),
    )
    db.commit()
    range_feed.send_soon("self-register")
    return EnrollOut(**result)


# ------------------------------------------------------------ red beacons (dw-beacon)

@router.post("/api/beacon")
def beacon(body: BeaconIn, request: Request, db: Session = Depends(get_db)):
    """dw-beacon on a box the red cell has taken calls here. No login: the red
    player's token is the proof, and the box's source address picks the blue
    team. Replies 200 on a good token even if the box is off any team network,
    so the beacon stays quiet; 403 on a bad token or no running event."""
    ip = _client_ip(request)
    if _too_many_fails(ip):
        raise HTTPException(status_code=429, detail="Too many bad beacons. Wait ten minutes.")
    try:
        result = red.ingest_beacon(db, body.token, ip, body.host, body.privilege, body.addresses)
    except red.RedError as err:
        _count_fail(ip)
        raise HTTPException(status_code=403, detail=str(err))
    return result


# ------------------------------------------------------------ team codes

@router.get("/api/teams/{team_id}/enroll-codes", response_model=list[EnrollCodeOut])
def list_team_codes(team_id: UUID, db: Session = Depends(get_db), user=Depends(get_current_user)):
    team = _team_or_404(db, team_id)
    assert_team_access(user, team, write=False)
    rows = (
        db.query(EnrollmentCode)
        .filter(EnrollmentCode.team_id == team.id)
        .order_by(EnrollmentCode.created_at.desc())
        .all()
    )
    return [_code_out(r, team) for r in rows]


@router.post("/api/teams/{team_id}/enroll-codes", response_model=EnrollCodeOut, status_code=201)
def make_team_code(
    team_id: UUID,
    body: EnrollCodeIn,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    team = _team_or_404(db, team_id)
    assert_team_access(user, team, write=True)
    code, row = make_code(
        db, side="blue", team_id=team.id, hours=body.hours, uses=body.uses,
        label=body.label, created_by=getattr(user, "id", None),
    )
    log_admin(db, actor_id=getattr(user, "id", None), kind="range.enroll_code",
              target=team.name, detail=f"blue, {body.uses} uses, {body.hours} h")
    db.commit()
    db.refresh(row)
    return _code_out(row, team, code)


# ------------------------------------------------------------ all codes, red codes

def _platform_admin(user=Depends(get_current_user)):
    assert_can_operate_range(user)
    return user


@router.get("/api/range/enroll-codes", response_model=list[EnrollCodeOut])
def list_codes(db: Session = Depends(get_db), _user=Depends(_platform_admin)):
    rows = db.query(EnrollmentCode).order_by(EnrollmentCode.created_at.desc()).all()
    teams = {t.id: t for t in db.query(Team).filter(
        Team.id.in_({r.team_id for r in rows if r.team_id})).all()} if rows else {}
    return [_code_out(r, teams.get(r.team_id)) for r in rows]


@router.post("/api/range/enroll-codes/red", response_model=EnrollCodeOut, status_code=201)
def make_red_code(body: RedCodeIn, db: Session = Depends(get_db), user=Depends(_platform_admin)):
    code, row = make_code(
        db, side="red", team_id=None, hours=body.hours, uses=body.uses,
        label=body.label, created_by=getattr(user, "id", None),
    )
    log_admin(db, actor_id=getattr(user, "id", None), kind="range.enroll_code",
              target="red cell", detail=f"red, {body.uses} uses, {body.hours} h")
    db.commit()
    db.refresh(row)
    return _code_out(row, None, code)


@router.delete("/api/range/enroll-codes/{code_id}", status_code=204)
def delete_code(code_id: UUID, db: Session = Depends(get_db), user=Depends(get_current_user)):
    row = db.get(EnrollmentCode, code_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Code not found")
    if row.team_id is not None and not is_platform_admin(user):
        assert_team_access(user, _team_or_404(db, row.team_id), write=True)
    else:
        assert_can_operate_range(user)
    db.delete(row)
    db.commit()
    return Response(status_code=204)


# ------------------------------------------------------------ for the service checker

@router.get("/api/range/services", response_model=list[TeamServiceOut])
def list_services(db: Session = Depends(get_db), _user=Depends(_platform_admin)):
    rows = (
        db.query(AssetService, RangeAsset, Team, TeamMarker)
        .join(RangeAsset, RangeAsset.id == AssetService.asset_id)
        .join(TeamAsset, TeamAsset.asset_id == RangeAsset.id)
        .join(Team, Team.id == TeamAsset.team_id)
        .outerjoin(TeamMarker, TeamMarker.team_id == Team.id)
        .all()
    )
    out = [
        TeamServiceOut(
            team_id=team.id,
            team_name=team.name,
            asset_name=asset.name,
            service=svc.service,
            address=str(svc.address),
            port=svc.port,
            proto=svc.proto,
            marker=marker.marker if marker else None,
        )
        for svc, asset, team, marker in rows
    ]
    out.sort(key=lambda s: (s.team_name, s.service, s.port))
    return out
