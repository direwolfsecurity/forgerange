# app/services/objectives.py
#
# Event objectives: check an answer someone typed, score it, and log it.
#
# Every answer is kept, right or wrong. An old flag, or another team's, is
# often the best clue to who is sharing with whom.
#
# The place (1st, 2nd, 3rd team) belongs to the objective, not to one flag
# value: a new flag never puts the full points back on the table.

from __future__ import annotations

import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal
from typing import Optional

from sqlalchemy.orm import Session

from app.models.defense import EventDefense, EventRedFinding
from app.models.objective import EventObjective, EventObjectiveFlag, EventSubmission
from app.services import flag_files
from app.services.practice.scoring import normalize_answer

TRIES_PER_MINUTE = 10
TYPED_MAX = 200
# Outcomes that mean the team or player has this objective.
HAS_IT = ("captured", "logged")


class TooFast(Exception):
    """More than TRIES_PER_MINUTE answers in the last minute."""


def _now() -> datetime:
    return datetime.now(timezone.utc)


# ------------------------------------------------------------------ flags

def make_flag() -> str:
    """The same form Practice labs use."""
    return "DW{" + secrets.token_hex(8) + "}"


def current_flag(db: Session, objective_id) -> Optional[EventObjectiveFlag]:
    return (db.query(EventObjectiveFlag)
            .filter(EventObjectiveFlag.objective_id == objective_id, EventObjectiveFlag.good_until.is_(None),
                    EventObjectiveFlag.waiting.is_(False)).first())


def new_flag(db: Session, defense: EventDefense, objective: EventObjective) -> EventObjectiveFlag:
    """Give the objective a new flag. The one before it stays good for one more round."""
    old = current_flag(db, objective.id)
    if old is not None:
        old.good_until = one_more_round(defense)
        db.flush()
    flag = EventObjectiveFlag(objective_id=objective.id, value=make_flag(), made_at=_now())
    db.add(flag)
    db.flush()
    return flag


def one_more_round(defense: EventDefense) -> datetime:
    """Until when a flag that was just replaced still counts."""
    # While paused nobody can submit, so the old flag's round starts at resume.
    start = defense.paused_at if defense.state == "paused" and defense.paused_at else _now()
    return start + timedelta(minutes=defense.round_minutes)


def pause_flags(db: Session, defense: EventDefense) -> None:
    """The event paused: remember when, so old flags don't run out meanwhile."""
    defense.paused_at = _now()


def resume_flags(db: Session, defense: EventDefense) -> None:
    """The event goes on: old flags that were still good at the pause get that
    time back, and new ones come that much later."""
    if defense.paused_at is None:
        return
    paused_for = _now() - defense.paused_at
    rows = (db.query(EventObjectiveFlag)
            .join(EventObjective, EventObjective.id == EventObjectiveFlag.objective_id)
            .filter(EventObjective.event_id == defense.event_id, EventObjectiveFlag.good_until > defense.paused_at))
    for flag in rows:
        flag.good_until += paused_for
    for objective in db.query(EventObjective).filter(EventObjective.event_id == defense.event_id,
                                                     EventObjective.rotate_at.isnot(None)):
        objective.rotate_at += paused_for
    defense.paused_at = None


# ------------------------------------------------------------------ points

def percent_for(defense: EventDefense, place: int) -> Decimal:
    """What the team in this place (1 = first) gets, in percent."""
    tiers = defense.tier_percents or []
    if place <= len(tiers):
        return Decimal(str(tiers[place - 1]))
    return defense.tier_after_percent


def _place(db: Session, objective_id, team_id) -> int:
    """The team's place on this objective: the one it already has, else the next."""
    order: list = []
    rows = (db.query(EventSubmission.team_id)
            .filter(EventSubmission.objective_id == objective_id, EventSubmission.outcome.in_(HAS_IT))
            .order_by(EventSubmission.at.asc(), EventSubmission.place.asc()))
    for (team,) in rows:
        if team not in order:
            order.append(team)
    return order.index(team_id) + 1 if team_id in order else len(order) + 1


# ------------------------------------------------------------------ checking an answer

@dataclass
class Match:
    objective: Optional[EventObjective] = None
    flag: Optional[EventObjectiveFlag] = None


def _match(db: Session, event_id, typed: str, question_id) -> Match:
    """What the text is: a flag of this event (any age), or the right answer to the question."""
    row = (db.query(EventObjective, EventObjectiveFlag)
           .join(EventObjectiveFlag, EventObjectiveFlag.objective_id == EventObjective.id)
           .filter(EventObjective.event_id == event_id, EventObjectiveFlag.value == typed).first())
    if row is not None:
        return Match(*row)
    question = db.get(EventObjective, question_id) if question_id else None
    if question is not None and question.event_id == event_id and question.kind == "fixed" and question.shown:
        if normalize_answer(typed) in {normalize_answer(a) for a in question.answers}:
            return Match(question)
    return Match()


def _has_it(db: Session, defense: EventDefense, match: Match, team_id, user_id) -> bool:
    query = db.query(EventSubmission.id).filter(
        EventSubmission.objective_id == match.objective.id, EventSubmission.team_id == team_id,
        EventSubmission.outcome.in_(HAS_IT))
    if defense.capture_by == "player":
        query = query.filter(EventSubmission.user_id == user_id)
    if defense.repeat_pays and match.flag is not None:
        query = query.filter(EventSubmission.flag_id == match.flag.id)
    return query.first() is not None


def take_turn(db: Session, defense: EventDefense, user) -> None:
    """One answer at a time per event, so two can't both be first, and not too
    many a minute per player (TooFast)."""
    db.query(EventDefense.event_id).filter(EventDefense.event_id == defense.event_id).with_for_update().one()
    recent = (db.query(EventSubmission.id)
              .filter(EventSubmission.event_id == defense.event_id, EventSubmission.user_id == user.id,
                      EventSubmission.at > _now() - timedelta(minutes=1)).count())
    if recent >= TRIES_PER_MINUTE:
        raise TooFast()


def submit(db: Session, defense: EventDefense, *, team, user, typed: str, question_id=None,
           address: str = "") -> EventSubmission:
    """Check, score and log one answer. The caller has checked that the user may
    answer for this team, and commits. Raises TooFast (nothing is kept then)."""
    take_turn(db, defense, user)
    now = _now()
    typed = typed.strip()[:TYPED_MAX]
    match = _match(db, defense.event_id, typed, question_id)
    row = EventSubmission(
        event_id=defense.event_id, at=now, team_id=team.id, team_name=team.name, user_id=user.id,
        username=user.username, address=address[:64], typed=typed, outcome="wrong", points=Decimal("0"),
        # A wrong try at a question still says which question it was for.
        objective_id=match.objective.id if match.objective else question_id,
        flag_id=match.flag.id if match.flag else None,
    )
    objective, flag = match.objective, match.flag
    if objective is not None:
        if objective.team_id == team.id:
            row.outcome = "own"
        elif _has_it(db, defense, match, team.id, user.id):
            row.outcome = "again"
        elif flag is not None and flag.good_until is not None and flag.good_until <= now:
            row.outcome = "expired"
        else:
            row.place = _place(db, objective.id, team.id)
            row.points = (objective.points * percent_for(defense, row.place) / 100).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP)
            row.outcome = "captured" if row.points > 0 else "logged"
            if flag is not None and flag.good_until is None and not defense.repeat_pays:
                flag_files.change_soon(objective)
    db.add(row)
    db.flush()
    if row.outcome == "captured":
        db.add(_finding(db, objective, row))
        db.flush()
    return row


def _finding(db: Session, objective: EventObjective, row: EventSubmission) -> EventRedFinding:
    """A capture on the list of red hits. blue_points is the full value; the
    tally takes it off blue only once per objective. A question costs blue
    nothing: reading a banner isn't a break-in (Tim 2026-12-30)."""
    from app.models.team import Team
    owner = db.get(Team, objective.team_id) if objective.team_id else None
    return EventRedFinding(
        event_id=row.event_id, team_id=objective.team_id, team_name=owner.name if owner else "",
        happened_at=row.at, technique_name="Flag captured" if objective.kind == "flag" else "Question answered",
        target=objective.box, source="capture", status="counted", points=row.points,
        blue_points=objective.points if objective.kind == "flag" else Decimal("0"),
        objective_id=objective.id, red_team_id=row.team_id, red_user_id=row.user_id, key=f"capture:{row.id}",
        note=f"{row.username}: {objective.question} (place {row.place})"[:500],
    )
