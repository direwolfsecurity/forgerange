# app/routes/defense.py
#
# Defense events (CCDC-style): set up, dry run, start / pause / resume / end,
# white cell adjustments, and the scoreboards (instructor, the team's own
# score, and a no-login link for a projector or a touch board).
#
# The score itself is in app/services/defense.py. The service checker runs
# the rounds; this only tells it when, and keeps what it found.

from __future__ import annotations

import csv
import io
import secrets
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import and_, func, or_
from sqlalchemy.orm import Session

from app.core.policies import assert_has_capability
from app.core.security import get_current_user
from app.db import get_db
from app.models.defense import EventAdjustment, EventDefense, EventRoundResult
from app.models.enums import EventPhase
from app.models.event import Event
from app.models.event_team import EventTeam
from app.models.objective import EventObjective
from app.models.school_class import ClassMember, SchoolClass
from app.models.team import Team
from app.models.team_member import TeamMember
from app.routes._event_guards import assert_can_manage_event, assert_can_read_event
from app.routes.checker import build_services
from app.schemas.defense import (
    HistoryCellOut, HistoryEventOut, HistoryOut, HistoryRowOut,
    LiveEventOut,
    AdjustmentIn,
    AdjustmentOut,
    BoardIn,
    BoardOut,
    BoardServiceOut,
    BoardTeamOut,
    DefenseIn,
    DefenseOut,
    DefenseTeamOut,
    DryRunCellOut,
    DryRunOut,
    MyDefenseOut,
    PublicLinkIn,
    StartIn,
    RoundPointOut,
    TeamScoreOut,
    TeamServiceHistoryOut,
)
from app.services import checker_feed, checker_live, defense as score, event_history, greyctl, objectives, team_snapshots
from app.services.operations.admin_log import log_admin
from app.services.team_equipment import is_platform_admin

router = APIRouter(prefix="/api/events/{event_id}/defense", tags=["Defense events"])
public_router = APIRouter(tags=["Defense events"])


# ------------------------------------------------------------ helpers

def _now() -> datetime:
    return datetime.now(timezone.utc)


def _event_or_404(db: Session, event_id: UUID) -> Event:
    event = db.get(Event, event_id)
    if event is None:
        raise HTTPException(status_code=404, detail="No such event")
    return event


def _can_manage(user, event: Event) -> bool:
    try:
        assert_can_manage_event(user=user, org_id=event.org_id, event_id=event.id)
    except HTTPException:
        return False
    return True


def _manage(user, event: Event) -> None:
    assert_can_manage_event(user=user, org_id=event.org_id, event_id=event.id)


def _defense(db: Session, event: Event, create: bool = False) -> EventDefense:
    row = db.get(EventDefense, event.id)
    if row is None:
        if not create:
            raise HTTPException(status_code=404, detail="This event has no defense scoring yet.")
        row = EventDefense(event_id=event.id, weights={})
        db.add(row)
        db.flush()
    return row


def _defense_to_read(db: Session, event: Event, manager: bool) -> EventDefense:
    """For pages the white cell opens before anything is saved: a blank one, not
    stored. Everyone else gets a 404 until the event has defense scoring."""
    if manager and db.get(EventDefense, event.id) is None:
        return EventDefense(event_id=event.id, weights={}, round_minutes=15, board_visible=True, state="setup",
                            last_round=0)
    return _defense(db, event)


def _checker_fail(err: checker_feed.CheckerError):
    raise HTTPException(status_code=err.status if err.status in (409, 422, 429) else 502, detail=str(err))


def _who(user):
    return getattr(user, "id", None)


def _weights(defense: EventDefense) -> dict[str, float]:
    out = {k: float(v) for k, v in score.DEFAULT_WEIGHTS.items()}
    out.update({k: float(v) for k, v in (defense.weights or {}).items()})
    return out


def _rounds_scored(db: Session, event_id) -> int:
    return db.query(EventRoundResult.round).filter(EventRoundResult.event_id == event_id).distinct().count()


def _out(db: Session, event: Event, defense: EventDefense, manager: bool) -> DefenseOut:
    teams = score.event_teams(db, event.id)
    return DefenseOut(
        event_id=event.id, event_name=event.name, checker=checker_feed.configured(), state=defense.state,
        path_id=defense.path_id, round_minutes=defense.round_minutes, weights=_weights(defense),
        board_visible=defense.board_visible, public_key=defense.public_key if manager else None,
        started_at=defense.started_at, ended_at=defense.ended_at, rounds_scored=_rounds_scored(db, event.id),
        teams=[DefenseTeamOut(team_id=t.id, name=t.name) for t in teams], can_manage=manager,
        greyctl=greyctl.configured(), grey_snapshot=defense.grey_snapshot,
        start_report=list(defense.start_report or []) if manager else [],
        score_by_name=bool(defense.score_by_name),
        team_domains=dict(defense.team_domains or {}) if manager else {},
        hostnames=score.hostnames_of(defense),
        red_points=float(defense.red_points if defense.red_points is not None else 25),
        ir_points=float(defense.ir_points if defense.ir_points is not None else 50),
        frozen_at=defense.frozen_at, **_capture_rules(defense),
    )


def _capture_rules(defense: EventDefense) -> dict:
    """The objective settings. A row that isn't saved yet has none: show the defaults."""
    return dict(
        tier_percents=[float(p) for p in (defense.tier_percents if defense.tier_percents is not None
                                          else [100, 75, 50])],
        tier_after_percent=float(defense.tier_after_percent or 0),
        capture_by=defense.capture_by or "team", repeat_pays=bool(defense.repeat_pays),
        who_submits=defense.who_submits or "red",
        red_cap_percent=(50 if defense.capture_by is None else
                         None if defense.red_cap_percent is None else float(defense.red_cap_percent)),
        floor_at_zero=defense.floor_at_zero is not False,
    )


def _send_services(db: Session, defense: EventDefense, user) -> list[str]:
    """Give the checker the path's services and every team's registered servers.
    All teams stay on the checker (their own Check buttons keep working); only
    the event's teams are scored."""
    if defense.path_id is None:
        raise HTTPException(status_code=409, detail="Pick the path whose services count first.")
    services, left_out = build_services(db, defense.path_id, None, user)
    services = score.apply_names(services, defense)
    services, more = checker_live.merged(db, services)
    try:
        checker_feed.call("POST", "/v1/services", services)
    except checker_feed.CheckerError as err:
        _checker_fail(err)
    return left_out + [n for n in more if n not in left_out]


def _set_clock(running: bool, minutes: Optional[int] = None) -> dict:
    body: dict = {"running": running}
    if minutes:
        body["round_minutes"] = minutes
    try:
        return checker_feed.call("POST", "/v1/clock", body)
    except checker_feed.CheckerError as err:
        _checker_fail(err)
        raise  # never reached


def _board_team(rank: int, line: score.TeamLine, public: bool) -> BoardTeamOut:
    services = []
    for s in sorted(line.services.values(), key=lambda s: s.service):
        services.append(BoardServiceOut(
            service=s.service, check_name=s.check_name, state=score.state_of(s.last_level, s.last_max),
            level=s.last_level, max_level=s.last_max,
            uptime=float(s.points / s.possible * 100) if s.possible else 0.0,
            points=float(s.points), problem=None if public else s.last_problem,
        ))
    return BoardTeamOut(
        rank=rank, team_id=None if public else line.team_id, name=line.name, side=line.side,
        score=float(line.total), service_points=float(line.service_points), adjustments=float(line.adjustments),
        injects=float(line.injects), incidents=float(line.incidents),
        questions=float(line.questions), red=float(line.red),
        red_earned=float(line.red_earned), red_spared=0 if public else float(line.red_spared),
        possible=float(line.possible), percent=round(line.percent, 1), services=services,
    )


def _board(db: Session, event: Event, defense: EventDefense, public: bool) -> BoardOut:
    error = score.pull(db, defense)
    lines, rounds = score.tally(db, event.id)
    return BoardOut(
        event_id=None if public else event.id, event_name=event.name, state=defense.state, rounds=rounds,
        round_minutes=defense.round_minutes, visible=defense.board_visible,
        checker_error=None if public else error, updated_at=_now(),
        teams=[_board_team(n, line, public) for n, line in enumerate(lines, start=1)],
    )


def _adjustment_out(adj: EventAdjustment, names: dict) -> AdjustmentOut:
    return AdjustmentOut(id=adj.id, team_id=adj.team_id, team_name=names.get(adj.team_id, ""), kind=adj.kind,
                         points=float(adj.points), reason=adj.reason, created_at=adj.created_at)


def _is_member(db: Session, team_id, user) -> bool:
    return db.query(TeamMember).filter(TeamMember.team_id == team_id,
                                       TeamMember.user_id == _who(user)).first() is not None


# ------------------------------------------------------------ settings

@router.get("", response_model=DefenseOut)
def get_defense(event_id: UUID, db: Session = Depends(get_db), user=Depends(get_current_user)):
    event = _event_or_404(db, event_id)
    assert_can_read_event(user=user, org_id=event.org_id)
    manager = _can_manage(user, event)
    return _out(db, event, _defense_to_read(db, event, manager), manager)


@router.put("", response_model=DefenseOut)
def set_defense(event_id: UUID, body: DefenseIn, db: Session = Depends(get_db), user=Depends(get_current_user)):
    """Path, round length and weights. Weights and round length only before the start."""
    event = _event_or_404(db, event_id)
    _manage(user, event)
    row = _defense(db, event, create=True)
    if body.path_id is not None:
        row.path_id = body.path_id
    if body.round_minutes is not None or body.weights is not None:
        if row.state != "setup":
            raise HTTPException(status_code=409, detail="Weights and round length are fixed once the event starts.")
        if body.round_minutes is not None:
            row.round_minutes = body.round_minutes
        if body.weights is not None:
            bad = [k for k, v in body.weights.items() if v < 0 or v > 1000 or not k or len(k) > 40]
            if bad:
                raise HTTPException(status_code=422, detail="Weights are 0 to 1000: " + ", ".join(bad))
            row.weights = {k: v for k, v in body.weights.items()}
    if body.score_by_name is not None:
        row.score_by_name = body.score_by_name
    if body.team_domains is not None:
        event_ids = {str(t.id) for t in score.event_teams(db, event.id)}
        clean: dict[str, str] = {}
        for team_id, domain in body.team_domains.items():
            domain = (domain or "").strip().lower().rstrip(".")
            if not domain:
                continue
            if team_id not in event_ids:
                raise HTTPException(status_code=422, detail="A domain is for a team that is not in this event.")
            if not score.DOMAIN_RE.match(domain):
                raise HTTPException(status_code=422, detail=f"{domain} is not a domain name (like kestrel.lab).")
            clean[team_id] = domain
        row.team_domains = clean
    if body.hostnames is not None:
        names: dict[str, str] = {}
        for service, label in body.hostnames.items():
            label = (label or "").strip().lower()
            if label and not score.LABEL_RE.match(label):
                raise HTTPException(status_code=422, detail=f"{label} is not a host name (like www).")
            names[service[:40]] = label    # "" = check this service by address
        row.hostnames = names
    if body.red_points is not None:
        row.red_points = Decimal(str(body.red_points))
    if body.ir_points is not None:
        row.ir_points = Decimal(str(body.ir_points))
    _set_capture_rules(row, body)
    row.updated_at = _now()
    db.commit()
    return _out(db, event, row, True)


def _set_capture_rules(row: EventDefense, body: DefenseIn) -> None:
    """How captures score is fixed at the start. The two limits that protect
    blue can still be tuned while the event runs."""
    sent = body.model_fields_set
    scoring = sent & {"tier_percents", "tier_after_percent", "capture_by", "repeat_pays", "who_submits"}
    if scoring and row.state != "setup":
        raise HTTPException(status_code=409, detail="How captures score is fixed once the event starts.")
    if "red_cap_percent" in sent or body.floor_at_zero is not None:
        if row.state == "ended":
            raise HTTPException(status_code=409, detail="The event has ended: its limits are fixed.")
    if body.tier_percents is not None:
        row.tier_percents = list(body.tier_percents)
    if body.tier_after_percent is not None:
        row.tier_after_percent = Decimal(str(body.tier_after_percent))
    if body.capture_by is not None:
        row.capture_by = body.capture_by
    if body.repeat_pays is not None:
        row.repeat_pays = body.repeat_pays
    if body.who_submits is not None:
        row.who_submits = body.who_submits
    if "red_cap_percent" in sent:      # null = no limit
        row.red_cap_percent = None if body.red_cap_percent is None else Decimal(str(body.red_cap_percent))
    if body.floor_at_zero is not None:
        row.floor_at_zero = body.floor_at_zero


# ------------------------------------------------------------ the clock

@router.post("/dry-run", response_model=DryRunOut)
def dry_run(event_id: UUID, db: Session = Depends(get_db), user=Depends(get_current_user)):
    """One round that is never scored, so the white cell can fix rows before the start."""
    event = _event_or_404(db, event_id)
    _manage(user, event)
    row = _defense(db, event, create=True)
    left_out = _send_services(db, row, user)
    try:
        data = checker_feed.call("POST", "/v1/rounds", timeout=120)
    except checker_feed.CheckerError as err:
        _checker_fail(err)
    names = {t.name for t in score.event_teams(db, event.id)}
    cells = [DryRunCellOut(team=r["team"], service=r["service"], address=r.get("address"),
                           level=int(r.get("level") or 0), max_level=int(r.get("max_level") or 0),
                           problem=score.problem_of(r))
             for r in data.get("results") or [] if r.get("team") in names]
    log_admin(db, actor_id=_who(user), kind="defense.dry_run", server="checker", target=event.name,
              detail=f"Dry run: round {data['round']}, {len(cells)} checks")
    db.commit()
    return DryRunOut(round=int(data["round"]), cells=cells, left_out=left_out)


@router.post("/start", response_model=DefenseOut)
def start(event_id: UUID, body: Optional[StartIn] = None, db: Session = Depends(get_db),
          user=Depends(get_current_user)):
    """Start the scored rounds. First, if asked and set up: save the grey
    (a greyctl snapshot) and snapshot every VM on each team's own Proxmox server.
    A greyctl failure stops the start (nothing changed); a team server that can't
    be snapshotted is only reported."""
    body = body or StartIn()
    event = _event_or_404(db, event_id)
    _manage(user, event)
    row = _defense(db, event, create=True)
    if row.state != "setup":
        raise HTTPException(status_code=409, detail="This event has already started.")
    teams = score.event_teams(db, event.id)
    if not teams:
        raise HTTPException(status_code=409, detail="Add the event's teams first.")
    report: list[str] = []
    _send_services(db, row, user)
    if body.grey_snapshot and greyctl.configured():
        name = greyctl.event_snapshot_name(event.id)
        try:
            report += greyctl.save_snapshot(name, f"ForgeRange defense event start: {event.name}")
        except greyctl.GreyError as err:
            raise HTTPException(status_code=502, detail=f"greyctl could not save the snapshot, so the event did "
                                                        f"not start: {err}. Untick it to start anyway.")
        row.grey_snapshot = name
    elif body.grey_snapshot:
        report.append("greyctl is not set up: the grey was not saved")
    if body.team_snapshots:
        snapname = team_snapshots.event_snapname(event.id)
        for team in teams:
            report += team_snapshots.snapshot_team(db, team, snapname, f"Defense event start: {event.name}")
    clock = _set_clock(True, row.round_minutes)
    row.first_round = int(clock.get("round") or 0)
    row.last_round = row.first_round
    row.state, row.started_at, row.updated_at = "running", _now(), _now()
    row.start_report = report[:500]
    event.phase = EventPhase.Active
    log_admin(db, actor_id=_who(user), kind="defense.start", server="checker", target=event.name,
              detail=f"Started: rounds every {row.round_minutes} min, after checker round {row.first_round}")
    db.commit()
    return _out(db, event, row, True)


@router.post("/pause", response_model=DefenseOut)
def pause(event_id: UUID, db: Session = Depends(get_db), user=Depends(get_current_user)):
    event = _event_or_404(db, event_id)
    _manage(user, event)
    row = _defense(db, event)
    if row.state != "running":
        raise HTTPException(status_code=409, detail="Only a running event can pause.")
    _set_clock(False)
    score.pull(db, row, force=True)
    row.state, row.updated_at = "paused", _now()
    objectives.pause_flags(db, row)
    event.phase = EventPhase.Pause
    log_admin(db, actor_id=_who(user), kind="defense.pause", server="checker", target=event.name, detail="Paused")
    db.commit()
    return _out(db, event, row, True)


@router.post("/resume", response_model=DefenseOut)
def resume(event_id: UUID, db: Session = Depends(get_db), user=Depends(get_current_user)):
    event = _event_or_404(db, event_id)
    _manage(user, event)
    row = _defense(db, event)
    if row.state != "paused":
        raise HTTPException(status_code=409, detail="Only a paused event can resume.")
    _set_clock(True, row.round_minutes)
    row.state, row.updated_at = "running", _now()
    objectives.resume_flags(db, row)
    event.phase = EventPhase.Active
    log_admin(db, actor_id=_who(user), kind="defense.resume", server="checker", target=event.name, detail="Resumed")
    db.commit()
    return _out(db, event, row, True)


@router.post("/end", response_model=DefenseOut)
def end(event_id: UUID, db: Session = Depends(get_db), user=Depends(get_current_user)):
    """Stop the rounds, keep the last ones, freeze the board."""
    event = _event_or_404(db, event_id)
    _manage(user, event)
    row = _defense(db, event)
    if row.state not in ("running", "paused"):
        raise HTTPException(status_code=409, detail="Only a running or paused event can end.")
    _set_clock(False)
    row.ended_at = _now()
    score.pull(db, row, force=True)
    row.state, row.updated_at = "ended", _now()
    # Freeze at End: the final scores, sides and members, kept for history.
    event_history.freeze(db, row)
    event.phase = EventPhase.Reporting
    log_admin(db, actor_id=_who(user), kind="defense.end", server="checker", target=event.name, detail="Ended")
    db.commit()
    return _out(db, event, row, True)


@router.post("/freeze", response_model=DefenseOut)
def refreeze(event_id: UUID, db: Session = Depends(get_db), user=Depends(get_current_user)):
    """After End: copy the scores again (for example after scoring the last
    incident reports). Who was on each team stays as it was at End."""
    event = _event_or_404(db, event_id)
    _manage(user, event)
    row = _defense(db, event)
    if row.state != "ended":
        raise HTTPException(status_code=409, detail="Only an ended event has final scores.")
    teams = event_history.freeze(db, row)
    log_admin(db, actor_id=_who(user), kind="defense.freeze", target=event.name,
              detail=f"Final scores updated ({teams} teams)")
    db.commit()
    return _out(db, event, row, True)


# ------------------------------------------------------------ white cell

@router.put("/board", response_model=DefenseOut)
def board_visibility(event_id: UUID, body: BoardIn, db: Session = Depends(get_db), user=Depends(get_current_user)):
    """Hide the scoreboard (and the public link) from everyone but the white cell, or show it again."""
    event = _event_or_404(db, event_id)
    _manage(user, event)
    row = _defense(db, event, create=True)
    row.board_visible, row.updated_at = body.visible, _now()
    db.commit()
    return _out(db, event, row, True)


@router.post("/public-link", response_model=DefenseOut)
def public_link(event_id: UUID, body: PublicLinkIn, db: Session = Depends(get_db), user=Depends(get_current_user)):
    """Make (or take away) the no-login scoreboard link. Making it again gives a new link."""
    event = _event_or_404(db, event_id)
    _manage(user, event)
    row = _defense(db, event, create=True)
    row.public_key = secrets.token_urlsafe(18) if body.on else None
    row.updated_at = _now()
    db.commit()
    return _out(db, event, row, True)


@router.get("/adjustments", response_model=list[AdjustmentOut])
def list_adjustments(event_id: UUID, db: Session = Depends(get_db), user=Depends(get_current_user)):
    event = _event_or_404(db, event_id)
    _manage(user, event)
    names = {t.id: t.name for t in score.event_teams(db, event.id)}
    rows = (db.query(EventAdjustment).filter(EventAdjustment.event_id == event.id)
            .order_by(EventAdjustment.created_at.desc()).all())
    return [_adjustment_out(a, names) for a in rows]


@router.post("/adjustments", response_model=AdjustmentOut)
def add_adjustment(event_id: UUID, body: AdjustmentIn, db: Session = Depends(get_db),
                   user=Depends(get_current_user)):
    event = _event_or_404(db, event_id)
    _manage(user, event)
    _defense(db, event, create=True)
    names = {t.id: t.name for t in score.event_teams(db, event.id)}
    if body.team_id not in names:
        raise HTTPException(status_code=422, detail="That team is not in this event.")
    adj = EventAdjustment(event_id=event.id, team_id=body.team_id, kind="white",
                          points=Decimal(str(body.points)), reason=body.reason.strip(), created_by=_who(user))
    db.add(adj)
    log_admin(db, actor_id=_who(user), kind="defense.adjust", target=event.name,
              detail=f"{names[body.team_id]}: {body.points:+g} ({body.reason.strip()})")
    db.commit()
    db.refresh(adj)
    return _adjustment_out(adj, names)


@router.delete("/adjustments/{adjustment_id}")
def delete_adjustment(event_id: UUID, adjustment_id: UUID, db: Session = Depends(get_db),
                      user=Depends(get_current_user)):
    event = _event_or_404(db, event_id)
    _manage(user, event)
    adj = db.get(EventAdjustment, adjustment_id)
    if adj is None or adj.event_id != event.id:
        raise HTTPException(status_code=404, detail="No such adjustment")
    log_admin(db, actor_id=_who(user), kind="defense.adjust", target=event.name,
              detail=f"Took back {float(adj.points):+g} ({adj.reason})")
    db.delete(adj)
    db.commit()
    return {"deleted": True}


# ------------------------------------------------------------ scoreboards

@router.get("/board", response_model=BoardOut)
def board(event_id: UUID, db: Session = Depends(get_db), user=Depends(get_current_user)):
    """The scoreboard. Everyone who can see the event, unless the white cell hid it."""
    event = _event_or_404(db, event_id)
    assert_can_read_event(user=user, org_id=event.org_id)
    row = _defense(db, event)
    manager = _can_manage(user, event)
    if not row.board_visible and not manager:
        raise HTTPException(status_code=403, detail="The white cell has hidden the scoreboard.")
    return _board(db, event, row, public=not manager)


@router.get("/teams/{team_id}", response_model=TeamScoreOut)
def team_score(event_id: UUID, team_id: UUID, db: Session = Depends(get_db), user=Depends(get_current_user)):
    """One team's own score: every round of every service, and the white cell's adjustments.
    Its members and the white cell only."""
    event = _event_or_404(db, event_id)
    row = _defense(db, event)
    if not (_can_manage(user, event) or _is_member(db, team_id, user)):
        raise HTTPException(status_code=403, detail="Only the team and the white cell see this.")
    score.pull(db, row)
    lines, _ = score.tally(db, event.id)
    found = next(((n, line) for n, line in enumerate(lines, start=1) if line.team_id == team_id), None)
    if found is None:
        raise HTTPException(status_code=404, detail="That team is not in this event.")
    rank, line = found
    history: dict[str, TeamServiceHistoryOut] = {}
    for r in (db.query(EventRoundResult)
              .filter(EventRoundResult.event_id == event.id, EventRoundResult.team_id == team_id)
              .order_by(EventRoundResult.round.asc())):
        h = history.setdefault(r.service, TeamServiceHistoryOut(service=r.service, check_name=r.check_name,
                                                                weight=float(r.weight), rounds=[]))
        h.rounds.append(RoundPointOut(round=r.round, at=r.round_at, level=r.level, max_level=r.max_level,
                                      points=float(r.points), problem=r.problem))
    names = {team_id: line.name}
    adjustments = [_adjustment_out(a, names) for a in db.query(EventAdjustment)
                   .filter(EventAdjustment.event_id == event.id, EventAdjustment.team_id == team_id)
                   .order_by(EventAdjustment.created_at.desc())]
    team_out = _board_team(rank if row.board_visible else 0, line, public=False)
    return TeamScoreOut(event_id=event.id, event_name=event.name, state=row.state, board_visible=row.board_visible,
                        team=team_out, history=sorted(history.values(), key=lambda h: h.service),
                        adjustments=adjustments)


@public_router.get("/api/me/defense", response_model=list[MyDefenseOut])
def my_defense(db: Session = Depends(get_db), user=Depends(get_current_user)):
    """Defense events my teams are in, for the My team page. One in set-up only
    shows to a blue team that has questions to answer."""
    team_ids = [m.team_id for m in db.query(TeamMember).filter(TeamMember.user_id == _who(user))]
    if not team_ids:
        return []
    rows = (db.query(EventDefense, Event, EventTeam)
            .join(Event, Event.id == EventDefense.event_id)
            .join(EventTeam, EventTeam.event_id == Event.id)
            .filter(EventTeam.team_id.in_(team_ids), or_(
                EventDefense.state != "setup",
                and_(EventTeam.side == "blue", db.query(EventObjective.id).filter(
                    EventObjective.event_id == Event.id, EventObjective.kind == "blue",
                    EventObjective.shown.is_(True)).exists())))
            .order_by(EventDefense.started_at.desc()).limit(10).all())
    out = []
    for defense, event, link in rows:
        score.pull(db, defense)
        lines, _ = score.tally(db, event.id)
        for rank, line in enumerate(lines, start=1):
            if line.team_id == link.team_id:
                out.append(MyDefenseOut(
                    event_id=event.id, event_name=event.name, state=defense.state, team_id=line.team_id,
                    team_name=line.name, score=float(line.total), percent=round(line.percent, 1),
                    rank=rank if defense.board_visible else None, teams_in_event=len(lines),
                ))
    return out


def _live_out(db: Session, defense: EventDefense, event: Event, link=None, team=None) -> LiveEventOut:
    """One live event for the strip: rounds scored so far and when the next one
    should come (last round + round length; the checker's clock decides)."""
    try:
        score.pull(db, defense)          # throttled; keeps the round count fresh
    except Exception:                     # the strip must never break a page
        db.rollback()
    last_at = (db.query(func.max(EventRoundResult.round_at))
               .filter(EventRoundResult.event_id == event.id).scalar())
    scored = max(0, (defense.last_round or 0) - (defense.first_round or 0))
    next_at = None
    if defense.state == "running":
        base = last_at or defense.started_at
        if base is not None:
            next_at = base + timedelta(minutes=defense.round_minutes)
    return LiveEventOut(
        event_id=event.id, event_name=event.name, state=defense.state,
        team_id=team.id if team else None, team_name=team.name if team else None,
        side=(link.side or "blue") if link else None, round=scored,
        round_minutes=defense.round_minutes, started_at=defense.started_at,
        last_round_at=last_at, next_round_at=next_at,
    )


@public_router.get("/api/me/live-events", response_model=list[LiveEventOut])
def my_live_events(db: Session = Depends(get_db), user=Depends(get_current_user)):
    """Running or paused defense events that one of MY teams is in. Competition
    mode is per player: a pickup event between two teams changes nothing for
    anyone else. More than one row means the player is in two live events."""
    team_ids = [m.team_id for m in db.query(TeamMember).filter(TeamMember.user_id == _who(user))]
    if not team_ids:
        return []
    rows = (db.query(EventDefense, Event, EventTeam, Team)
            .join(Event, Event.id == EventDefense.event_id)
            .join(EventTeam, EventTeam.event_id == Event.id)
            .join(Team, Team.id == EventTeam.team_id)
            .filter(EventTeam.team_id.in_(team_ids), EventDefense.state.in_(("running", "paused")))
            .order_by(EventDefense.started_at.desc()).all())
    return [_live_out(db, defense, event, link, team) for defense, event, link, team in rows]


@public_router.get("/api/defense/live", response_model=list[LiveEventOut])
def live_events_i_run(db: Session = Depends(get_db), user=Depends(get_current_user)):
    """Running or paused defense events this person can manage (the white cell's
    strip). Players get an empty list."""
    rows = (db.query(EventDefense, Event)
            .join(Event, Event.id == EventDefense.event_id)
            .filter(EventDefense.state.in_(("running", "paused")))
            .order_by(EventDefense.started_at.desc()).all())
    out = []
    for defense, event in rows:
        try:
            assert_can_manage_event(user=user, org_id=event.org_id, event_id=event.id)
        except HTTPException:
            continue
        out.append(_live_out(db, defense, event))
    return out


@public_router.get("/api/public/scoreboard/{key}", response_model=BoardOut)
def public_board(key: str, db: Session = Depends(get_db)):
    """The no-login scoreboard for a projector or touch board. Team names, scores and
    up/down only; no reasons, no addresses. Gone when the white cell hides the board."""
    if not key or len(key) > 64:
        raise HTTPException(status_code=404, detail="No such scoreboard")
    row = db.query(EventDefense).filter(EventDefense.public_key == key).one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="No such scoreboard")
    event = db.get(Event, row.event_id)
    if not row.board_visible:
        return BoardOut(event_name=event.name, state=row.state, rounds=0, round_minutes=row.round_minutes,
                        visible=False, updated_at=_now(), teams=[])
    return _board(db, event, row, public=True)


# ------------------------------------------------------------ event history (migration 037)

def _history_scope(db: Session, user, class_id: Optional[UUID]):
    """Teachers: their own school (super admin: every school, or theirs if
    they have one). A class narrows it to that class's students."""
    assert_has_capability(user=user, capability="teams:read", org_id=getattr(user, "org_id", None))
    admin = is_platform_admin(user)
    org_id = getattr(user, "org_id", None)
    students = None
    if class_id:
        klass = db.get(SchoolClass, class_id)
        if klass is None or (not admin and klass.org_id != org_id):
            raise HTTPException(status_code=404, detail="Class not found")
        students = {m.user_id for m in db.query(ClassMember)
                    .filter(ClassMember.class_id == klass.id, ClassMember.role == "student")}
    return org_id, students


def _history_rows(rows) -> list[HistoryRowOut]:
    return [HistoryRowOut(id=r.key, name=r.name,
                          cells={str(k): HistoryCellOut(**vars(c)) for k, c in r.cells.items()})
            for r in rows]


@public_router.get("/api/defense/history", response_model=HistoryOut)
def event_history_view(class_id: Optional[UUID] = None, since: Optional[datetime] = None,
                       until: Optional[datetime] = None, db: Session = Depends(get_db),
                       user=Depends(get_current_user)):
    """Every ended defense event: each team's and each player's final place,
    side and score, as frozen at End. For Class > Progress > Event history."""
    org_id, students = _history_scope(db, user, class_id)
    events, teams, players = event_history.history(db, org_id=org_id, students=students,
                                                   since=since, until=until)
    return HistoryOut(
        events=[HistoryEventOut(event_id=e.event_id, name=e.name, ended_at=e.ended_at,
                                teams_in_event=e.teams_in_event) for e in events],
        teams=_history_rows(teams), players=_history_rows(players))


@public_router.get("/api/defense/history.csv")
def event_history_csv(class_id: Optional[UUID] = None, since: Optional[datetime] = None,
                      until: Optional[datetime] = None, db: Session = Depends(get_db),
                      user=Depends(get_current_user)):
    """The same, one line per player per event, for a gradebook."""
    org_id, students = _history_scope(db, user, class_id)
    events, _teams, players = event_history.history(db, org_id=org_id, students=students,
                                                    since=since, until=until)
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["player", "event", "ended", "team", "side", "place", "teams", "score",
                     "service_percent", "red_earned"])
    for p in players:
        for e in events:
            c = p.cells.get(e.event_id)
            if c is None:
                continue
            writer.writerow([p.name, e.name, e.ended_at.date().isoformat() if e.ended_at else "",
                             c.team_name, c.side, c.rank, c.teams_in_event, f"{c.total:g}",
                             f"{c.percent:g}", f"{c.red_earned:g}"])
    return Response(content=out.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="event-history.csv"'})
