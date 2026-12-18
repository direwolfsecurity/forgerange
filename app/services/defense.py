# app/services/defense.py
#
# Defense events (CCDC-style): the score.
#
# The service checker runs a round every few minutes and tries each team's
# services at four levels: ping, handshake, health, integrity. The checks are
# cumulative, so a service earns 25% of its weight for each level it reaches
# (Tim, 2026-12-18). A level a service doesn't use (a VPN with ping off) is
# passed by the checker, so it still counts.
#
# ForgeRange pulls each scored round from the checker and keeps it for the
# whole event. Only clock rounds after the event started count: the dry run
# and rounds run by hand are never scored. The white cell can add or take
# away points, always with a reason.

from __future__ import annotations

import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import ROUND_HALF_UP, Decimal
from typing import Optional

from sqlalchemy.orm import Session

from app.models.defense import EventAdjustment, EventDefense, EventRoundResult
from app.models.event_team import EventTeam
from app.models.team import Team
from app.services import checker_feed

LEVELS = 4                       # ping, handshake, health, integrity
DEFAULT_WEIGHT = Decimal("10")
# Tim's proposed weights, by check name (the checker's check file).
DEFAULT_WEIGHTS: dict[str, int] = {
    "website": 10, "dns": 10, "mail": 10, "directory": 10, "specialty": 15, "vpn": 10,
}
PULL_EVERY_SECONDS = 15          # don't ask the checker more often than this per event
_last_pull: dict[str, float] = {}


# ------------------------------------------------------------------ points

def weight_for(weights: dict, check_name: str, service: str) -> Decimal:
    """The weight of a service: by its check name, then by its id, else the default."""
    for key in (check_name, service):
        if key and key in weights:
            return Decimal(str(weights[key]))
    for key in (check_name, service):
        if key and key in DEFAULT_WEIGHTS:
            return Decimal(DEFAULT_WEIGHTS[key])
    return DEFAULT_WEIGHT


def points_for(weight: Decimal, level: int) -> Decimal:
    """25% of the weight for each level reached (at most four)."""
    reached = max(0, min(int(level), LEVELS))
    return (weight * reached / LEVELS).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def check_name(result: dict) -> str:
    """website.json -> website. Registered servers use the same check files."""
    name = result.get("check_file") or ""
    return name[:-5] if name.endswith(".json") else name


def problem_of(result: dict) -> str:
    """The first level that didn't pass, in the checker's own words."""
    for level in result.get("levels") or []:
        if level.get("state") in ("fail", "missing", "none"):
            return f"{level.get('name', '')}: {level.get('detail', '')}"[:300]
    return ""


def parse_time(text) -> Optional[datetime]:
    if not text:
        return None
    try:
        value = datetime.fromisoformat(str(text).replace("Z", "+00:00"))
    except ValueError:
        return None
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


# ------------------------------------------------------------------ teams

def event_teams(db: Session, event_id) -> list[Team]:
    return (db.query(Team).join(EventTeam, EventTeam.team_id == Team.id)
            .filter(EventTeam.event_id == event_id).order_by(Team.name.asc()).all())


# ------------------------------------------------------------------ pulling rounds

def scored(defense: EventDefense, summary: dict) -> bool:
    """Is this checker round part of the event? Clock rounds after the start, before the end."""
    if defense.first_round is None or summary.get("reason") != "clock":
        return False
    if int(summary["round"]) <= defense.first_round:
        return False
    started = parse_time(summary.get("started"))
    if defense.ended_at and started and started > defense.ended_at:
        return False
    return True


def store_round(db: Session, defense: EventDefense, data: dict, teams: list[Team]) -> int:
    """Keep one round's results for the event's teams. Returns how many rows were added."""
    by_name = {t.name: t for t in teams}
    at = parse_time(data.get("started")) or datetime.now(timezone.utc)
    have = {(r.team_name, r.service) for r in db.query(EventRoundResult.team_name, EventRoundResult.service)
            .filter(EventRoundResult.event_id == defense.event_id, EventRoundResult.round == data["round"])}
    added = 0
    for result in data.get("results") or []:
        team = by_name.get(result.get("team"))
        if team is None or (result["team"], result["service"]) in have:
            continue
        name = check_name(result)
        weight = weight_for(defense.weights or {}, name, result["service"])
        db.add(EventRoundResult(
            event_id=defense.event_id, round=int(data["round"]), round_at=at, team_id=team.id,
            team_name=team.name, service=result["service"], check_name=name,
            level=int(result.get("level") or 0), max_level=int(result.get("max_level") or 0),
            weight=weight, points=points_for(weight, int(result.get("level") or 0)),
            problem=problem_of(result),
        ))
        added += 1
    return added


def pull(db: Session, defense: EventDefense, force: bool = False) -> Optional[str]:
    """Fetch new scored rounds from the checker. Returns an error sentence, or None."""
    if defense.first_round is None or not checker_feed.configured():
        return None
    key = str(defense.event_id)
    if not force and time.monotonic() - _last_pull.get(key, 0) < PULL_EVERY_SECONDS:
        return None
    _last_pull[key] = time.monotonic()
    since = max(defense.last_round or 0, defense.first_round)
    try:
        summaries = checker_feed.call("GET", f"/v1/rounds?since={since}")
        teams = event_teams(db, defense.event_id)
        newest = since
        for summary in sorted(summaries, key=lambda s: int(s["round"])):
            number = int(summary["round"])
            if scored(defense, summary):
                store_round(db, defense, checker_feed.call("GET", f"/v1/rounds/{number}"), teams)
            newest = max(newest, number)
    except checker_feed.CheckerError as err:
        db.commit()
        return str(err)
    defense.last_round = newest
    db.commit()
    return None


# ------------------------------------------------------------------ the board

@dataclass
class ServiceLine:
    service: str
    check_name: str
    weight: Decimal
    points: Decimal = Decimal("0")
    possible: Decimal = Decimal("0")
    rounds: int = 0
    last_level: int = 0
    last_max: int = 0
    last_problem: str = ""
    last_round: int = 0


@dataclass
class TeamLine:
    team_id: object
    name: str
    services: dict[str, ServiceLine] = field(default_factory=dict)
    adjustments: Decimal = Decimal("0")

    @property
    def service_points(self) -> Decimal:
        return sum((s.points for s in self.services.values()), Decimal("0"))

    @property
    def possible(self) -> Decimal:
        return sum((s.possible for s in self.services.values()), Decimal("0"))

    @property
    def total(self) -> Decimal:
        return self.service_points + self.adjustments

    @property
    def percent(self) -> float:
        """Service points out of the points possible so far (adjustments not included)."""
        return float(self.service_points / self.possible * 100) if self.possible else 0.0


def tally(db: Session, event_id) -> tuple[list[TeamLine], int]:
    """Every event team's line, best first, and how many rounds were scored."""
    teams = event_teams(db, event_id)
    lines = {t.id: TeamLine(team_id=t.id, name=t.name) for t in teams}
    rows = (db.query(EventRoundResult).filter(EventRoundResult.event_id == event_id)
            .order_by(EventRoundResult.round.asc()).all())
    rounds = set()
    for row in rows:
        line = lines.get(row.team_id)
        if line is None:
            continue
        rounds.add(row.round)
        s = line.services.get(row.service)
        if s is None:
            s = line.services[row.service] = ServiceLine(row.service, row.check_name, row.weight)
        s.points += row.points
        s.possible += row.weight
        s.rounds += 1
        if row.round >= s.last_round:
            s.last_round, s.last_level, s.last_max, s.last_problem = row.round, row.level, row.max_level, row.problem
    for adj in db.query(EventAdjustment).filter(EventAdjustment.event_id == event_id):
        if adj.team_id in lines:
            lines[adj.team_id].adjustments += adj.points
    ordered = sorted(lines.values(), key=lambda t: (-t.total, t.name))
    return ordered, len(rounds)


def state_of(level: int, max_level: int) -> str:
    """For the board: up = every level it has, partly = some, down = none."""
    if max_level and level >= max_level:
        return "up"
    if level > 0:
        return "partly"
    return "down"
