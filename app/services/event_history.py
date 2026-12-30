# app/services/event_history.py
#
# Freeze at End and Event history (menu plan, Tim 2026-12-18).
#
# freeze(): when a defense event ends, copy every team's final score, place
#   and side, and who was on each team, into event_final_teams and
#   event_final_members. Later changes to rosters, teams or settings never
#   rewrite those rows. The white cell can refresh the scores after End
#   (for example after scoring the last incident reports); the members stay
#   as they were at End.
#
# history(): every frozen event of one school, one row per team and one
#   per player, for Class > Progress > Event history and its CSV.

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy.orm import Session

from app.models.defense import EventDefense, EventFinalMember, EventFinalTeam
from app.models.event import Event
from app.models.team_member import TeamMember
from app.models.user import User
from app.services import defense as score


def _now() -> datetime:
    return datetime.now(timezone.utc)


def freeze(db: Session, defense: EventDefense) -> int:
    """Copy the final results of an ended event. Returns how many teams.
    The first freeze also copies the members; a later one keeps them."""
    lines, rounds = score.tally(db, defense.event_id)
    first_time = defense.frozen_at is None
    now = _now()
    db.query(EventFinalTeam).filter(EventFinalTeam.event_id == defense.event_id).delete()
    for rank, line in enumerate(lines, start=1):
        db.add(EventFinalTeam(
            event_id=defense.event_id, team_id=line.team_id, team_name=line.name, side=line.side,
            rank=rank, teams_in_event=len(lines), total=line.total, service_points=line.service_points,
            possible=line.possible, injects=line.injects, incidents=line.incidents, red=line.red,
            red_earned=line.red_earned, adjustments=line.adjustments, questions=line.questions, rounds=rounds, frozen_at=now))
    if first_time:
        team_ids = [line.team_id for line in lines]
        members = (db.query(TeamMember.team_id, User.id, User.username)
                   .join(User, User.id == TeamMember.user_id)
                   .filter(TeamMember.team_id.in_(team_ids)).all()) if team_ids else []
        for team_id, user_id, username in members:
            db.add(EventFinalMember(event_id=defense.event_id, team_id=team_id,
                                    user_id=user_id, username=username))
    defense.frozen_at = now
    db.flush()
    return len(lines)


# ------------------------------------------------------------ history

@dataclass
class HistoryEvent:
    event_id: object
    name: str
    ended_at: Optional[datetime]
    teams_in_event: int


@dataclass
class HistoryCell:
    team_name: str
    side: str
    rank: int
    teams_in_event: int
    total: float
    percent: float
    red_earned: float


@dataclass
class HistoryRow:
    key: object                 # team_id or user_id
    name: str                   # team name or username
    cells: dict = field(default_factory=dict)   # event_id -> HistoryCell


def _cell(row: EventFinalTeam) -> HistoryCell:
    percent = float(row.service_points / row.possible * 100) if row.possible else 0.0
    return HistoryCell(team_name=row.team_name, side=row.side, rank=row.rank, teams_in_event=row.teams_in_event,
                       total=float(row.total), percent=round(percent, 1), red_earned=float(row.red_earned))


def history(db: Session, *, org_id, students: Optional[set] = None,
            since: Optional[datetime] = None, until: Optional[datetime] = None):
    """Frozen events, oldest first, with team rows and player rows.
    org_id None = every school (super admin). students: only these user ids
    (a class), and only the teams they were on."""
    query = (db.query(Event, EventDefense).join(EventDefense, EventDefense.event_id == Event.id)
             .filter(EventDefense.frozen_at.isnot(None)))
    if org_id is not None:
        query = query.filter(Event.org_id == org_id)
    if since is not None:
        query = query.filter(EventDefense.ended_at >= since)
    if until is not None:
        query = query.filter(EventDefense.ended_at <= until)
    pairs = sorted(query.all(), key=lambda p: (p[1].ended_at or p[1].frozen_at, p[0].name))
    event_ids = [e.id for e, _ in pairs]
    finals = (db.query(EventFinalTeam).filter(EventFinalTeam.event_id.in_(event_ids)).all()
              if event_ids else [])
    members = (db.query(EventFinalMember).filter(EventFinalMember.event_id.in_(event_ids)).all()
               if event_ids else [])
    if students is not None:
        members = [m for m in members if m.user_id in students]
        keep = {(m.event_id, m.team_id) for m in members}
        finals = [f for f in finals if (f.event_id, f.team_id) in keep]

    by_team_event = {(f.event_id, f.team_id): f for f in finals}
    seen_events = {f.event_id for f in finals}
    events = [HistoryEvent(event_id=e.id, name=e.name, ended_at=d.ended_at,
                           teams_in_event=next((f.teams_in_event for f in finals if f.event_id == e.id), 0))
              for e, d in pairs if e.id in seen_events]

    order = {e.event_id: n for n, e in enumerate(events)}
    finals.sort(key=lambda f: order.get(f.event_id, 0))
    teams: dict = {}
    for f in finals:
        row = teams.setdefault(f.team_id, HistoryRow(key=f.team_id, name=f.team_name))
        row.cells[f.event_id] = _cell(f)
        row.name = f.team_name   # the newest name wins (events run oldest first)
    players: dict = {}
    for m in members:
        f = by_team_event.get((m.event_id, m.team_id))
        if f is None:
            continue
        row = players.setdefault(m.user_id, HistoryRow(key=m.user_id, name=m.username))
        row.cells[m.event_id] = _cell(f)
    return (events,
            sorted(teams.values(), key=lambda r: r.name.lower()),
            sorted(players.values(), key=lambda r: r.name.lower()))
