# app/routes/objectives.py
#
# Defense events: objectives. The white cell makes flags and questions and
# reads the log of everything typed; players submit answers for their team.

from __future__ import annotations

from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.db import get_db
from app.models.defense import EventDefense
from app.models.event_team import EventTeam
from app.models.objective import EventObjective, EventObjectiveFlag, EventSubmission
from app.models.team import Team
from app.routes._event_guards import assert_can_read_event
from app.routes.defense import _defense, _event_or_404, _manage
from app.routes.defense_play import _member_of, _team_names, _who
from app.schemas.objective import (
    MyObjectivesOut, ObjectiveIn, ObjectiveOut, ObjectiveUpdate, PlayerObjectiveOut, SubmissionOut, SubmitIn, SubmitOut,
)
from app.services import objectives as svc
from app.services.operations.admin_log import log_admin

router = APIRouter(prefix="/api/events/{event_id}/defense", tags=["Defense events"])

LOG_MAX = 500

MESSAGES = {
    "captured": "Captured!",
    "logged": "Right, but other teams got there first. It is logged with no points.",
    "again": "You already have this one. It is logged as \"still has access\", with no points.",
    "expired": "That flag has been replaced. Go and read the new one.",
    "own": "That is on your own team's box, so it doesn't score.",
    "wrong": "Not right.",
}


def _objective(db: Session, event, objective_id: UUID) -> EventObjective:
    row = db.get(EventObjective, objective_id)
    if row is None or row.event_id != event.id:
        raise HTTPException(status_code=404, detail="No such objective")
    return row


def _not_ended(defense: EventDefense) -> None:
    if defense.state == "ended":
        raise HTTPException(status_code=409, detail="The event has ended.")


def _out(db: Session, row: EventObjective, names: dict) -> ObjectiveOut:
    flag = svc.current_flag(db, row.id) if row.kind == "flag" else None
    captures = (db.query(EventSubmission.team_name)
                .filter(EventSubmission.objective_id == row.id, EventSubmission.outcome.in_(svc.HAS_IT))
                .order_by(EventSubmission.at.asc()))
    return ObjectiveOut(
        id=row.id, kind=row.kind, question=row.question, team_id=row.team_id, team_name=names.get(row.team_id, ""),
        box=row.box, points=float(row.points), answers=list(row.answers or []), shown=row.shown,
        flag=flag.value if flag else None, flag_made_at=flag.made_at if flag else None,
        captured_by=list(dict.fromkeys(name for (name,) in captures)))


# ------------------------------------------------------------ the white cell

@router.get("/objectives", response_model=list[ObjectiveOut])
def list_objectives(event_id: UUID, db: Session = Depends(get_db), user=Depends(get_current_user)):
    event = _event_or_404(db, event_id)
    _manage(user, event)
    names = _team_names(db, event.id)
    rows = db.query(EventObjective).filter(EventObjective.event_id == event.id).order_by(EventObjective.created_at)
    out = [_out(db, r, names) for r in rows]
    return sorted(out, key=lambda o: (o.team_name == "", o.team_name.lower(), o.box.lower()))


@router.post("/objectives", response_model=ObjectiveOut, status_code=201)
def add_objective(event_id: UUID, body: ObjectiveIn, db: Session = Depends(get_db), user=Depends(get_current_user)):
    event = _event_or_404(db, event_id)
    _manage(user, event)
    defense = _defense(db, event, create=True)
    _not_ended(defense)
    names = _team_names(db, event.id)
    if body.team_id is not None and body.team_id not in names:
        raise HTTPException(status_code=422, detail="That team is not in this event.")
    if body.kind == "fixed" and not body.answers:
        raise HTTPException(status_code=422, detail="A question needs at least one right answer.")
    if body.kind == "flag" and body.answers:
        raise HTTPException(status_code=422, detail="ForgeRange makes the flag: leave the answers empty.")
    row = EventObjective(event_id=event.id, kind=body.kind, question=body.question, team_id=body.team_id,
                         box=body.box, points=Decimal(str(body.points)), answers=body.answers, shown=body.shown,
                         created_by=_who(user))
    db.add(row)
    db.flush()
    if row.kind == "flag":
        svc.new_flag(db, defense, row)
    db.commit()
    return _out(db, row, names)


@router.put("/objectives/{objective_id}", response_model=ObjectiveOut)
def update_objective(event_id: UUID, objective_id: UUID, body: ObjectiveUpdate, db: Session = Depends(get_db),
                     user=Depends(get_current_user)):
    """New points only count for captures from now on."""
    event = _event_or_404(db, event_id)
    _manage(user, event)
    row = _objective(db, event, objective_id)
    if body.answers is not None:
        if row.kind != "fixed":
            raise HTTPException(status_code=422, detail="Only a question has answers to change.")
        row.answers = body.answers
    if body.question is not None:
        row.question = body.question
    if body.box is not None:
        row.box = body.box
    if body.points is not None:
        row.points = Decimal(str(body.points))
    if body.shown is not None:
        row.shown = body.shown
    db.commit()
    return _out(db, row, _team_names(db, event.id))


@router.delete("/objectives/{objective_id}")
def delete_objective(event_id: UUID, objective_id: UUID, db: Session = Depends(get_db),
                     user=Depends(get_current_user)):
    event = _event_or_404(db, event_id)
    _manage(user, event)
    row = _objective(db, event, objective_id)
    if db.query(EventSubmission.id).filter(EventSubmission.objective_id == row.id).first():
        raise HTTPException(status_code=409, detail="Someone has already answered it, so it stays in the log. "
                                                    "Hide it or set its points to 0 instead.")
    db.delete(row)
    db.commit()
    return {"deleted": True}


@router.post("/objectives/{objective_id}/new-flag", response_model=ObjectiveOut)
def replace_flag(event_id: UUID, objective_id: UUID, db: Session = Depends(get_db), user=Depends(get_current_user)):
    """A new flag, to put on the box by hand. The one before stays good for one more round."""
    event = _event_or_404(db, event_id)
    _manage(user, event)
    defense = _defense(db, event)
    _not_ended(defense)
    row = _objective(db, event, objective_id)
    if row.kind != "flag":
        raise HTTPException(status_code=422, detail="A question with a fixed answer has no flag.")
    # Lock the objective: two clicks at once would both try to be the current flag.
    db.query(EventObjective.id).filter(EventObjective.id == row.id).with_for_update().one()
    svc.new_flag(db, defense, row)
    names = _team_names(db, event.id)
    log_admin(db, actor_id=_who(user), kind="defense.new_flag", target=event.name,
              detail=f"New flag: {names.get(row.team_id, 'no team')}, {row.box or row.question}")
    db.commit()
    return _out(db, row, names)


@router.get("/submissions", response_model=list[SubmissionOut])
def list_submissions(event_id: UUID, db: Session = Depends(get_db), user=Depends(get_current_user)):
    """Everything typed, right or wrong, newest first (the last LOG_MAX)."""
    event = _event_or_404(db, event_id)
    _manage(user, event)
    names = _team_names(db, event.id)
    rows = (db.query(EventSubmission, EventObjective, EventObjectiveFlag)
            .outerjoin(EventObjective, EventObjective.id == EventSubmission.objective_id)
            .outerjoin(EventObjectiveFlag, EventObjectiveFlag.id == EventSubmission.flag_id)
            .filter(EventSubmission.event_id == event.id)
            .order_by(EventSubmission.at.desc()).limit(LOG_MAX))
    made: dict = {}         # objective -> when each of its flags was made
    for objective_id, at in (db.query(EventObjectiveFlag.objective_id, EventObjectiveFlag.made_at)
                             .join(EventObjective, EventObjective.id == EventObjectiveFlag.objective_id)
                             .filter(EventObjective.event_id == event.id)):
        made.setdefault(objective_id, []).append(at)
    return [SubmissionOut(
        id=s.id, at=s.at, team_name=s.team_name, username=s.username, address=s.address, typed=s.typed,
        outcome=s.outcome, question=o.question if o else "", box=o.box if o else "",
        owner_name=names.get(o.team_id, "") if o else "",
        old_flag=bool(f and any(f.made_at < at <= s.at for at in made[f.objective_id])),
        place=s.place, points=float(s.points)) for s, o, f in rows]


# ------------------------------------------------------------ players

def _may_submit(db: Session, defense: EventDefense, team_id) -> bool:
    if defense.who_submits == "any":
        return True
    side = db.query(EventTeam.side).filter(EventTeam.event_id == defense.event_id,
                                           EventTeam.team_id == team_id).scalar()
    return side == "red"


@router.get("/my-objectives/{team_id}", response_model=MyObjectivesOut)
def my_objectives(event_id: UUID, team_id: UUID, db: Session = Depends(get_db), user=Depends(get_current_user)):
    event = _event_or_404(db, event_id)
    assert_can_read_event(user=user, org_id=event.org_id)
    defense = _defense(db, event)
    _member_of(db, event.id, team_id, user)
    can_submit = _may_submit(db, defense, team_id)
    out = MyObjectivesOut(can_submit=can_submit, tier_percents=[float(p) for p in defense.tier_percents],
                          tier_after_percent=float(defense.tier_after_percent), capture_by=defense.capture_by,
                          objectives=[])
    if not can_submit or defense.state == "setup":
        return out
    query = db.query(EventSubmission).filter(
        EventSubmission.event_id == event.id, EventSubmission.team_id == team_id,
        EventSubmission.outcome.in_(svc.HAS_IT))
    if defense.capture_by == "player":
        query = query.filter(EventSubmission.user_id == _who(user))
    earned: dict = {}
    for s in query:
        earned[s.objective_id] = earned.get(s.objective_id, 0.0) + float(s.points)
    names = _team_names(db, event.id)
    for o in (db.query(EventObjective).filter(EventObjective.event_id == event.id)
              .order_by(EventObjective.created_at)):
        # A team isn't told what is on its own boxes.
        if o.team_id == team_id or not (o.shown or o.id in earned):
            continue
        out.objectives.append(PlayerObjectiveOut(
            id=o.id, kind=o.kind, question=o.question, team_name=names.get(o.team_id, ""), box=o.box,
            points=float(o.points), captured=o.id in earned, earned=earned.get(o.id, 0.0)))
    return out


@router.post("/submit", response_model=SubmitOut)
def submit(event_id: UUID, body: SubmitIn, request: Request, db: Session = Depends(get_db),
           user=Depends(get_current_user)):
    """A player types a flag, or the answer to a question."""
    event = _event_or_404(db, event_id)
    assert_can_read_event(user=user, org_id=event.org_id)
    defense = _defense(db, event)
    _member_of(db, event.id, body.team_id, user)
    if defense.state != "running":
        raise HTTPException(status_code=409, detail="The event is paused." if defense.state == "paused"
                            else "The event is not running.")
    if not _may_submit(db, defense, body.team_id):
        raise HTTPException(status_code=403, detail="Only red teams submit in this event.")
    if body.objective_id is not None and not _objective(db, event, body.objective_id).shown:
        raise HTTPException(status_code=404, detail="No such objective")
    try:
        row = svc.submit(db, defense, team=db.get(Team, body.team_id), user=user, typed=body.answer,
                         question_id=body.objective_id, address=request.client.host if request.client else "")
    except svc.TooFast:
        raise HTTPException(status_code=429, detail=f"At most {svc.TRIES_PER_MINUTE} tries a minute. Wait a little.")
    db.commit()
    return SubmitOut(outcome=row.outcome, message=MESSAGES[row.outcome], points=float(row.points), place=row.place)
