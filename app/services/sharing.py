# app/services/sharing.py
#
# Who may be passing flags to whom. Reads the log of everything typed in a
# defense event and finds teams whose flags line up.
#
# These are clues, never proof: on a team's own box every visitor reads the
# same file, so two teams can honestly type the same flag minutes apart.
# Nothing here gives or takes points. That is for the white cell.
#
# Left out on purpose: questions with a fixed answer (everyone types the same
# right answer), wrong answers, and a team typing its own box's flag.

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Iterable, Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.objective import EventObjective, EventObjectiveFlag, EventSubmission

# The same flag from two teams this close together is a clue. An old flag is one however long it took.
CLOSE = timedelta(minutes=10)
COUNTS = ("captured", "logged", "again", "expired")


@dataclass
class Typed:
    """One team typing one flag value."""
    at: datetime
    team: str
    username: str
    address: str
    flag: object                # the flag value's id
    objective: object
    old: bool = False           # a newer flag was already on the box
    expired: bool = False       # too old to count


@dataclass
class Clue:
    first: Typed
    later: Typed

    @property
    def same_address(self) -> bool:
        return bool(self.first.address) and self.first.address == self.later.address


@dataclass
class Pair:
    """Two teams (by name, in order) and every flag that lines up between them."""
    teams: tuple
    clues: list = field(default_factory=list)


def find(rows: Iterable[Typed]) -> tuple[list[Pair], list[Typed]]:
    """The pairs of teams with clues, most first, and the expired flags no other
    team had typed before (someone was slow, or was handed it)."""
    by_flag: dict = {}
    for row in sorted(rows, key=lambda r: r.at):
        # Only a team's first time with a flag says anything.
        by_flag.setdefault(row.flag, {}).setdefault(row.team, row)
    pairs: dict = {}
    alone = []
    for teams in by_flag.values():
        in_order = list(teams.values())
        for n, later in enumerate(in_order):
            if n == 0 and later.expired:
                alone.append(later)
            for first in in_order[:n]:
                if later.old or later.at - first.at <= CLOSE:
                    names = tuple(sorted((first.team, later.team)))
                    pairs.setdefault(names, Pair(names)).clues.append(Clue(first, later))
    for pair in pairs.values():
        pair.clues.sort(key=lambda c: c.later.at, reverse=True)
    return (sorted(pairs.values(), key=lambda p: (-len(p.clues), p.teams)),
            sorted(alone, key=lambda r: r.at, reverse=True))


def flag_starts(db: Session, event_id) -> dict:
    """{objective id: when each of its flags became the current one}"""
    since = func.coalesce(EventObjectiveFlag.placed_at, EventObjectiveFlag.made_at)
    starts: dict = {}
    for objective_id, at in (db.query(EventObjectiveFlag.objective_id, since)
                             .join(EventObjective, EventObjective.id == EventObjectiveFlag.objective_id)
                             .filter(EventObjective.event_id == event_id, EventObjectiveFlag.waiting.is_(False))):
        starts.setdefault(objective_id, []).append(at)
    return starts


def was_old(flag: Optional[EventObjectiveFlag], at: datetime, starts: dict) -> bool:
    """Had a newer flag already taken this one's place at that time?"""
    if flag is None or flag.waiting:
        return False
    mine = flag.placed_at or flag.made_at
    return any(mine < other <= at for other in starts.get(flag.objective_id, []))


def for_event(db: Session, event_id) -> tuple[list[Pair], list[Typed]]:
    starts = flag_starts(db, event_id)
    rows = (db.query(EventSubmission, EventObjectiveFlag)
            .join(EventObjectiveFlag, EventObjectiveFlag.id == EventSubmission.flag_id)
            .filter(EventSubmission.event_id == event_id, EventSubmission.outcome.in_(COUNTS)))
    return find(Typed(at=s.at, team=s.team_name, username=s.username, address=s.address, flag=f.id,
                      objective=f.objective_id, old=was_old(f, s.at, starts), expired=s.outcome == "expired")
                for s, f in rows)
