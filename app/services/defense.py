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

import hashlib
import ipaddress
import re
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import ROUND_HALF_UP, Decimal
from typing import Optional

from sqlalchemy.orm import Session

from app.models.defense import (
    EventAdjustment, EventDefense, EventIncidentReport, EventInject, EventInjectAnswer, EventRedFinding,
    EventRoundResult,
)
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
                # Each scoring round, every live beacon earns its red player.
                from app.services import red
                red.score_beacons_for_round(db, defense, number)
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
    side: str = "blue"
    services: dict[str, ServiceLine] = field(default_factory=dict)
    adjustments: Decimal = Decimal("0")
    injects: Decimal = Decimal("0")        # scored inject answers
    incidents: Decimal = Decimal("0")      # scored incident reports
    questions: Decimal = Decimal("0")      # blue questions about its own network
    red: Decimal = Decimal("0")            # red hits against this blue team (taken off)
    red_spared: Decimal = Decimal("0")     # red hits the per-round limit kept off this team
    red_earned: Decimal = Decimal("0")     # what this team earned by attacking (added)
    floor: bool = False                    # a blue total never goes below zero

    @property
    def service_points(self) -> Decimal:
        return sum((s.points for s in self.services.values()), Decimal("0"))

    @property
    def possible(self) -> Decimal:
        return sum((s.possible for s in self.services.values()), Decimal("0"))

    @property
    def total(self) -> Decimal:
        if self.side == "red":
            # A red team scores what it earned, plus any white-cell adjustment.
            return self.red_earned + self.adjustments
        # A blue team earns by attacking only when the event lets any team submit.
        total = (self.service_points + self.injects + self.incidents + self.questions + self.red_earned + self.adjustments
                 - self.red)
        return max(total, Decimal("0")) if self.floor else total

    @property
    def percent(self) -> float:
        """Service points out of the points possible so far (adjustments not included)."""
        return float(self.service_points / self.possible * 100) if self.possible else 0.0


def blue_losses(hits: list[EventRedFinding], rounds: dict[int, tuple[datetime, Decimal]],
                cap_percent: Optional[Decimal]) -> tuple[Decimal, Decimal]:
    """What the counted hits on one blue team take off it: (taken, spared by the limit).

    hits: oldest first. rounds: round number -> (when it ran, the service points
    this team could earn in it).

    1. An objective costs its owner once, at the first capture that counts.
    2. In one round red can take at most cap_percent of what the team could earn
       in it. A hit belongs to the round its beacon scored in, else to the first
       round that ran after it. Hits after the last round share one more, worth
       the same as the last. Before any round has run there is no limit yet."""
    numbers = sorted(rounds)
    lost: dict[int, Decimal] = {}
    paid: set = set()
    for hit in hits:
        if hit.objective_id is not None:
            if hit.objective_id in paid:
                continue
            paid.add(hit.objective_id)
        points = hit.blue_points if hit.blue_points is not None else hit.points
        number = hit.round if hit.round in rounds else next(
            (n for n in numbers if rounds[n][0] >= hit.happened_at), (numbers[-1] + 1) if numbers else 0)
        lost[number] = lost.get(number, Decimal("0")) + points
    total = sum(lost.values(), Decimal("0"))
    if cap_percent is None or not numbers:
        return total, Decimal("0")
    taken = Decimal("0")
    for number, points in lost.items():
        possible = rounds[number if number in rounds else numbers[-1]][1]
        taken += min(points, (possible * cap_percent / 100).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
    return taken, total - taken


def tally(db: Session, event_id) -> tuple[list[TeamLine], int]:
    """Every event team's line, best first, and how many rounds were scored."""
    teams = event_teams(db, event_id)
    sides = {et.team_id: et.side for et in
             db.query(EventTeam).filter(EventTeam.event_id == event_id)}
    defense = db.get(EventDefense, event_id)
    floor = bool(defense and defense.floor_at_zero)
    lines = {t.id: TeamLine(team_id=t.id, name=t.name, side=sides.get(t.id, "blue"), floor=floor) for t in teams}
    rows = (db.query(EventRoundResult).filter(EventRoundResult.event_id == event_id)
            .order_by(EventRoundResult.round.asc()).all())
    rounds = set()
    team_rounds: dict = {t.id: {} for t in teams}      # team -> round -> (when, points it could earn)
    for row in rows:
        line = lines.get(row.team_id)
        if line is None:
            continue
        rounds.add(row.round)
        so_far = team_rounds[row.team_id].get(row.round, (row.round_at, Decimal("0")))[1]
        team_rounds[row.team_id][row.round] = (row.round_at, so_far + row.weight)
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
    answers = (db.query(EventInjectAnswer).join(EventInject, EventInject.id == EventInjectAnswer.inject_id)
               .filter(EventInject.event_id == event_id, EventInjectAnswer.score.isnot(None)))
    for ans in answers:
        if ans.team_id in lines:
            lines[ans.team_id].injects += ans.score
    for rep in db.query(EventIncidentReport).filter(EventIncidentReport.event_id == event_id,
                                                    EventIncidentReport.score.isnot(None)):
        if rep.team_id in lines:
            lines[rep.team_id].incidents += rep.score
    from app.services import blue_questions
    for team_id, points in blue_questions.earned(db, event_id).items():
        if team_id in lines:
            lines[team_id].questions = points
    hits = (db.query(EventRedFinding).filter(EventRedFinding.event_id == event_id,
                                             EventRedFinding.status == "counted")
            .order_by(EventRedFinding.happened_at.asc(), EventRedFinding.created_at.asc()).all())
    for team_id, line in lines.items():
        # Red keeps all it earned; only what blue loses is limited.
        line.red, line.red_spared = blue_losses([h for h in hits if h.team_id == team_id], team_rounds[team_id],
                                                defense.red_cap_percent if defense else None)
    for hit in hits:
        if hit.red_team_id in lines:
            lines[hit.red_team_id].red_earned += hit.points
    ordered = sorted(lines.values(), key=lambda t: (-t.total, t.name))
    return ordered, len(rounds)


def state_of(level: int, max_level: int) -> str:
    """For the board: up = every level it has, partly = some, down = none."""
    if max_level and level >= max_level:
        return "up"
    if level > 0:
        return "partly"
    return "down"


# ------------------------------------------------------------------ score by DNS name

# Which name each service answers on, by service id: www.<team domain>.
# Services with no name here (the directory is inside, the specialty server
# varies) keep their address. The white cell can change these per event.
DEFAULT_HOSTNAMES: dict[str, str] = {"website": "www", "dns": "ns1", "mail": "mail", "vpn": "vpn"}
DOMAIN_RE = re.compile(r"^(?=.{3,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$")
LABEL_RE = re.compile(r"^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$")


def hostnames_of(defense: EventDefense) -> dict[str, str]:
    out = dict(DEFAULT_HOSTNAMES)
    out.update({k: v for k, v in (defense.hostnames or {}).items()})
    return {k: v for k, v in out.items() if v}


def apply_names(services: dict, defense: EventDefense) -> dict:
    """With score_by_name on, an event team's service is checked at <name>.<team domain>.

    The domain also goes to the checker as the team value {domain}, which the
    DNS checks use either way. A team without a domain keeps its addresses."""
    domains = {k: v for k, v in (defense.team_domains or {}).items() if v}
    names = hostnames_of(defense)
    for team in services.get("teams", []):
        domain = domains.get(str(team.get("team_id")))
        if not domain:
            continue
        team.setdefault("vars", {})["domain"] = domain
        if not defense.score_by_name:
            continue
        for svc in team.get("services", []):
            label = names.get(svc.get("id"))
            if label and svc.get("address"):
                svc["address"] = f"{label}.{domain}"
    return services


# ------------------------------------------------------------------ the red ledger

# Caldera marks a link that ran and worked with status 0. Anything else (failed,
# timed out, discarded, still queued) is not a hit.
SUCCESS = {"0", "success"}


def _norm(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (name or "").lower())


def ledger_key(row: dict) -> str:
    raw = "|".join(str(row.get(k, "")) for k in ("time", "operation", "target_paw", "target_host", "ability",
                                                 "technique_id", "command"))
    return hashlib.sha256(raw.encode()).hexdigest()[:32]


def team_networks(db: Session, teams: list[Team]) -> list[tuple[object, object]]:
    """(network, team) pairs to find the team an attacked address belongs to."""
    from app.models.path import PathTeamState
    from app.models.range_asset import RangeAsset
    from app.models.team_asset import TeamAsset
    nets: list[tuple[object, object]] = []
    by_id = {t.id: t for t in teams}
    rows = (db.query(TeamAsset.team_id, RangeAsset.seat_network, RangeAsset.addresses)
            .join(RangeAsset, RangeAsset.id == TeamAsset.asset_id)
            .filter(TeamAsset.team_id.in_(list(by_id))).all()) if by_id else []
    for team_id, seat_net, addresses in rows:
        values = [seat_net] + [a.get("address") if isinstance(a, dict) else a for a in (addresses or [])]
        for value in values:
            try:
                nets.append((ipaddress.ip_network(str(value), strict=False), by_id[team_id]))
            except (ValueError, TypeError):
                pass
    for st in db.query(PathTeamState).filter(PathTeamState.team_id.in_(list(by_id))).all() if by_id else []:
        seat = getattr(st, "seat", None)
        if seat:
            try:
                nets.append((ipaddress.ip_network(f"192.168.{int(seat)}.0/24"), by_id[st.team_id]))
            except ValueError:
                pass
    # Most specific network first.
    nets.sort(key=lambda pair: -pair[0].prefixlen)
    return nets


def team_for(row: dict, teams: list[Team], nets) -> Optional[Team]:
    """The event team a ledger row hit: by its team name, else by the target's address."""
    by_name = {_norm(t.name): t for t in teams}
    hit = by_name.get(_norm(str(row.get("team", ""))))
    if hit is not None:
        return hit
    host = str(row.get("target_host") or "").strip()
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return None
    for net, team in nets:
        if ip.version == net.version and ip in net:
            return team
    return None


@dataclass
class ImportResult:
    added: int = 0
    already: int = 0
    not_a_hit: int = 0
    outside_event: int = 0
    no_team: list[str] = field(default_factory=list)


def import_ledger(db: Session, defense: EventDefense, rows: list[dict], actor_id=None) -> ImportResult:
    """Add the ledger's hits on this event's teams, during the event, once each.

    Each hit takes off the event's red_points. The white cell can change a
    hit's points or dismiss it afterwards."""
    teams = event_teams(db, defense.event_id)
    nets = team_networks(db, teams)
    start = defense.started_at
    end = defense.ended_at
    have = {k for (k,) in db.query(EventRedFinding.key).filter(EventRedFinding.event_id == defense.event_id)}
    out = ImportResult()
    for row in rows:
        if str(row.get("status", "")).strip().lower() not in SUCCESS:
            out.not_a_hit += 1
            continue
        at = parse_time(str(row.get("time") or ""))
        if at is None or (start and at < start) or (end and at > end):
            out.outside_event += 1
            continue
        team = team_for(row, teams, nets)
        if team is None:
            label = str(row.get("team") or row.get("target_host") or "?")
            if label not in out.no_team:
                out.no_team.append(label)
            continue
        key = ledger_key(row)
        if key in have:
            out.already += 1
            continue
        have.add(key)
        db.add(EventRedFinding(
            event_id=defense.event_id, team_id=team.id, team_name=team.name, happened_at=at,
            tactic=str(row.get("tactic") or "")[:80], technique_id=str(row.get("technique_id") or "")[:40],
            technique_name=str(row.get("technique_name") or "")[:200],
            target=str(row.get("target_host") or row.get("target_paw") or "")[:200],
            ability=str(row.get("ability") or "")[:200], operation=str(row.get("operation") or "")[:200],
            source="caldera", status="counted", points=defense.red_points, key=key, created_by=actor_id,
        ))
        out.added += 1
    db.flush()
    return out
