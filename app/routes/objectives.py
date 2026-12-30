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
from app.models.objective import BoxKey, EventFlagAlert, EventObjective, EventObjectiveFlag, EventSubmission, FlagHelper
from app.models.range_asset import RangeAsset
from app.models.team import Team
from app.routes._event_guards import assert_can_read_event
from app.routes.defense import _defense, _event_or_404, _manage
from app.routes.defense_play import _member_of, _team_names, _who
from app.schemas.objective import (
    BlueQuestionOut, SuggestedQuestion,
    FlagAlertOut, FlagBox, FlagServer, MyObjectivesOut, ObjectiveIn, ObjectiveOut, ObjectiveUpdate, PlayerObjectiveOut,
    SharingClueOut, SharingOut, SharingPairOut, StaleFlagOut, SubmissionOut, SubmitIn, SubmitOut,
)
from app.services import blue_questions as blue, box_flags, flag_files, objectives as svc, sharing
from app.services.lockdown.target import RANGE_POOL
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
        captured_by=list(dict.fromkeys(name for (name,) in captures)), **_on_box(db, row), **_for_blue(db, row, names))


def _for_blue(db: Session, row: EventObjective, names: dict) -> dict:
    """How a blue question stands for each blue team."""
    if row.kind != blue.KIND:
        return {}
    teams = sorted(blue.blue_teams(db, row.event_id), key=lambda t: names.get(t, ""))
    return {"team_answers": {t: a for t, a in (row.team_answers or {}).items()},
            "unanswerable": [names.get(t, "") for t in teams if not blue.answers_for(row, t)],
            "out_of_tries": [names.get(t, "") for t in teams
                             if blue.tries_left(db, row, t) == 0 and blue.answered(db, row.id, t) is None]}


def _on_box(db: Session, row: EventObjective) -> dict:
    """How the flag stands on its box, for a flag that isn't put there by hand."""
    if row.place is None:
        return {}
    by_itself = box_flags.fresh(row)
    common = {"path": flag_files.PLACES[row.place][0], "vmid": row.vmid,
              "next_flag_waiting": flag_files.waiting_flag(db, row.id) is not None,
              "box_key": box_flags.key_state(db, row)}
    if row.vmid is None:
        state = ("gone" if row.asset_id is None else "new" if row.self_checked_at is None
                 else "silent" if not by_itself else "failed" if row.self_detail else "ok")
        return {**common, "box_state": state, "box_detail": row.self_detail, "box_checked_at": row.self_checked_at,
                "box_via": "box" if state == "ok" else None}
    server = db.get(RangeAsset, row.asset_id) if row.asset_id else None
    helper = db.get(FlagHelper, row.asset_id) if row.asset_id else None
    silent = flag_files.helper_state(helper) in ("none", "silent")
    state = "silent" if silent else row.box_state or "new"
    common["server_name"] = server.name if server else ""
    if state not in ("ok", "new") and by_itself and not row.self_detail:
        return {**common, "box_state": "ok", "box_checked_at": row.self_checked_at, "box_via": "box",
                "helper_state": state}
    return {**common, "box_state": state, "box_detail": row.box_detail, "box_checked_at": row.box_checked_at,
            "box_via": "helper" if state == "ok" else None}


def _check_place(db: Session, event, body: ObjectiveIn) -> None:
    """The box a flag goes to must be one of that team's, and free."""
    if body.vmid is None and body.asset_id is None and body.place is None:
        return
    if body.kind == "flag" and body.vmid is None and body.asset_id and body.place:
        return _check_registered(db, event, body)
    if body.kind != "flag" or body.vmid is None or body.asset_id is None or body.place is None:
        raise HTTPException(status_code=422, detail="Only a flag goes on a box, and it needs the server, the box "
                                                    "and the place.")
    teams = {body.team_id} if body.team_id else set()
    found = next(((t, h) for a, t, h in flag_files.servers(db, teams) if a.id == body.asset_id), None)
    if found is None or found[0] != body.team_id:
        raise HTTPException(status_code=422, detail="That server isn't this team's.")
    if found[1] is None:
        raise HTTPException(status_code=409, detail="That server has no flag helper yet (Admin > Proxmox).")
    if not any(g["vmid"] == body.vmid and flag_files.holds_flags(g) for g in found[1].guests):
        raise HTTPException(status_code=422, detail="That box can't hold a flag, or isn't on the server any more.")
    # One at a time per server, so two clicks can't both take the same place.
    db.query(FlagHelper.asset_id).filter(FlagHelper.asset_id == body.asset_id).with_for_update().one()
    _check_free(db, event, body)


def _check_registered(db: Session, event, body: ObjectiveIn) -> None:
    """A registered box that fetches its own flags."""
    if not any(a.id == body.asset_id for a, _, _ in _registered(db, {body.team_id} if body.team_id else set())):
        raise HTTPException(status_code=422, detail="That box isn't this team's, has no key yet (run dw-register on "
                                                    "it), or gets its flags from its server's flag helper.")
    db.query(BoxKey.asset_id).filter(BoxKey.asset_id == body.asset_id).with_for_update().one()
    _check_free(db, event, body)


def _registered(db: Session, team_ids: set) -> list:
    with_helper = {t for _, t, h in flag_files.servers(db, team_ids) if h is not None}
    return box_flags.boxes(db, team_ids, with_helper)


def _check_free(db: Session, event, body: ObjectiveIn) -> None:
    other = flag_files.taken_by(db, body.asset_id, body.vmid, body.place)
    if other is not None:
        where = "this event" if other.event_id == event.id else f"the event {_event_or_404(db, other.event_id).name}"
        raise HTTPException(status_code=409, detail=f"That box already has a {body.place} flag in {where}.")


def _check_blue(row_answers: list, team_answers: dict, names: dict) -> dict:
    """The team answers to keep: only teams of this event, only ones with an answer."""
    if any(t not in names for t in team_answers):
        raise HTTPException(status_code=422, detail="A team with an answer is not in this event.")
    kept = {str(t): list(a) for t, a in team_answers.items() if a}
    if not row_answers and not kept:
        raise HTTPException(status_code=422, detail="A question needs at least one right answer.")
    return kept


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
    team_answers: dict = {}
    if body.kind == blue.KIND:
        if body.team_id is not None or body.box:
            raise HTTPException(status_code=422, detail="A blue question is for every blue team, not one team's box.")
        team_answers = _check_blue(body.answers, body.team_answers, names)
    elif body.team_answers:
        raise HTTPException(status_code=422, detail="Only a blue question has answers per team.")
    if body.kind == "fixed" and not body.answers:
        raise HTTPException(status_code=422, detail="A question needs at least one right answer.")
    if body.kind == "flag" and body.answers:
        raise HTTPException(status_code=422, detail="ForgeRange makes the flag: leave the answers empty.")
    _check_place(db, event, body)
    row = EventObjective(event_id=event.id, kind=body.kind, question=body.question, team_id=body.team_id,
                         box=body.box, points=Decimal(str(body.points)), answers=body.answers, shown=body.shown, team_answers=team_answers,
                         created_by=_who(user), asset_id=body.asset_id, vmid=body.vmid, place=body.place)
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
    names = _team_names(db, event.id)
    if body.answers is not None or body.team_answers is not None:
        _new_answers(row, body, names)
    if body.question is not None:
        row.question = body.question
    if body.box is not None:
        row.box = body.box
    if body.points is not None:
        row.points = Decimal(str(body.points))
    if body.shown is not None:
        row.shown = body.shown
    db.commit()
    return _out(db, row, names)


def _new_answers(row: EventObjective, body: ObjectiveUpdate, names: dict) -> None:
    if row.kind == "flag" or (body.team_answers is not None and row.kind != blue.KIND):
        raise HTTPException(status_code=422, detail="Only a question has answers to change.")
    answers = row.answers if body.answers is None else body.answers
    if row.kind == blue.KIND:
        sent = body.team_answers
        if sent is None:
            sent = {t: a for t, a in ((UUID(k), v) for k, v in (row.team_answers or {}).items()) if t in names}
        kept = _check_blue(answers, sent, names)
        if (answers, kept) != (row.answers, row.team_answers):
            row.answers_at = flag_files._now()      # everyone gets their tries back
        row.team_answers = kept
    elif not answers:
        raise HTTPException(status_code=422, detail="A question needs at least one right answer.")
    row.answers = answers


@router.get("/suggested-questions", response_model=list[SuggestedQuestion])
def suggested_questions(event_id: UUID, db: Session = Depends(get_db), user=Depends(get_current_user)):
    """Blue questions whose answers the inventory knows, for the white cell to read and use."""
    event = _event_or_404(db, event_id)
    _manage(user, event)
    return [SuggestedQuestion(question=q, team_answers=a)
            for q, a in blue.suggestions(db, blue.blue_teams(db, event.id))]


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
    """A new flag. The one before stays good for one more round after the change:
    now when it is put on the box by hand, else once the helper has put it there."""
    event = _event_or_404(db, event_id)
    _manage(user, event)
    defense = _defense(db, event)
    _not_ended(defense)
    row = _objective(db, event, objective_id)
    if row.kind != "flag":
        raise HTTPException(status_code=422, detail="A question with a fixed answer has no flag.")
    # Lock the objective: two clicks at once would both try to be the current flag.
    db.query(EventObjective.id).filter(EventObjective.id == row.id).with_for_update().one()
    if row.place is None:
        svc.new_flag(db, defense, row)
    else:
        flag_files.make_next(db, row)
    names = _team_names(db, event.id)
    log_admin(db, actor_id=_who(user), kind="defense.new_flag", target=event.name,
              detail=f"New flag: {names.get(row.team_id, 'no team')}, {row.box or row.question}")
    db.commit()
    return _out(db, row, names)


@router.post("/objectives/{objective_id}/box-key/reset", response_model=ObjectiveOut)
def reset_box_key(event_id: UUID, objective_id: UUID, db: Session = Depends(get_db), user=Depends(get_current_user)):
    """For 30 minutes, dw-register on the box may get a key. One it has stops working now."""
    event = _event_or_404(db, event_id)
    _manage(user, event)
    _not_ended(_defense(db, event))
    row = _objective(db, event, objective_id)
    if not box_flags.open_for_key(db, row):
        raise HTTPException(status_code=409, detail="That box hasn't run dw-register for this team.")
    names = _team_names(db, event.id)
    log_admin(db, actor_id=_who(user), kind="defense.box_key", target=event.name,
              detail=f"Allowed a new flag key: {names.get(row.team_id, 'no team')}, {row.box}")
    db.commit()
    return _out(db, row, names)


@router.get("/flag-servers", response_model=list[FlagServer])
def list_flag_servers(event_id: UUID, db: Session = Depends(get_db), user=Depends(get_current_user)):
    """Where flags can go: the teams' Proxmox servers and their boxes, then the
    registered boxes that fetch their own."""
    event = _event_or_404(db, event_id)
    _manage(user, event)
    teams = set(_team_names(db, event.id))
    seen = flag_files._now() - flag_files.SILENT_AFTER
    return [FlagServer(
        asset_id=asset.id, name=asset.name, team_id=team_id, helper=flag_files.helper_state(helper),
        boxes=[FlagBox(vmid=g["vmid"], name=g["name"] or str(g["vmid"]), kind=g["kind"],
                       running=g["status"] == "running", hidden=g["pool"] == RANGE_POOL)
               for g in sorted(helper.guests if helper else [], key=lambda g: g["vmid"])
               if flag_files.holds_flags(g)])
        for asset, team_id, helper in flag_files.servers(db, teams)] + [FlagServer(
            asset_id=asset.id, name=asset.name, team_id=team_id, helper="box",
            boxes=[FlagBox(name=asset.name, kind=asset.kind, hidden=False,
                           running=key.last_seen is not None and key.last_seen > seen)])
            for asset, team_id, key in _registered(db, teams)]


@router.get("/flag-alerts", response_model=list[FlagAlertOut])
def list_flag_alerts(event_id: UUID, db: Session = Depends(get_db), user=Depends(get_current_user)):
    """Flags that were deleted or changed on their box, newest first. Each was put back."""
    event = _event_or_404(db, event_id)
    _manage(user, event)
    names = _team_names(db, event.id)
    rows = (db.query(EventFlagAlert, EventObjective)
            .join(EventObjective, EventObjective.id == EventFlagAlert.objective_id)
            .filter(EventFlagAlert.event_id == event.id).order_by(EventFlagAlert.last_at.desc()).limit(LOG_MAX))
    return [FlagAlertOut(id=a.id, kind=a.kind, team_name=names.get(o.team_id, ""), box=o.box, question=o.question,
                         first_at=a.first_at, last_at=a.last_at, times=a.times) for a, o in rows]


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
    starts = sharing.flag_starts(db, event.id)
    return [SubmissionOut(
        id=s.id, at=s.at, team_name=s.team_name, username=s.username, address=s.address, typed=s.typed,
        outcome=s.outcome, question=o.question if o else "", box=o.box if o else "",
        owner_name=names.get(o.team_id, "") if o else "",
        old_flag=sharing.was_old(f, s.at, starts),
        place=s.place, points=float(s.points)) for s, o, f in rows]


@router.get("/sharing", response_model=SharingOut)
def sharing_map(event_id: UUID, db: Session = Depends(get_db), user=Depends(get_current_user)):
    """White cell: which teams' flags line up. Clues, not proof; no points change."""
    event = _event_or_404(db, event_id)
    _manage(user, event)
    names = _team_names(db, event.id)
    objectives = {o.id: o for o in db.query(EventObjective).filter(EventObjective.event_id == event.id)}

    def what(typed: sharing.Typed) -> dict:
        o = objectives[typed.objective]
        return {"question": o.question, "box": o.box, "owner_name": names.get(o.team_id, "")}

    pairs, alone = sharing.for_event(db, event.id)
    return SharingOut(
        close_minutes=int(sharing.CLOSE.total_seconds() // 60),
        pairs=[SharingPairOut(teams=list(p.teams), clues=[SharingClueOut(
            **what(c.later), first_team=c.first.team, first_user=c.first.username, first_at=c.first.at,
            later_team=c.later.team, later_user=c.later.username, later_at=c.later.at,
            old_flag=c.later.old, same_address=c.same_address) for c in p.clues]) for p in pairs],
        stale=[StaleFlagOut(**what(t), team=t.team, username=t.username, at=t.at) for t in alone])


# ------------------------------------------------------------ players

def _may_submit(db: Session, defense: EventDefense, team_id) -> bool:
    if defense.who_submits == "any":
        return True
    side = db.query(EventTeam.side).filter(EventTeam.event_id == defense.event_id,
                                           EventTeam.team_id == team_id).scalar()
    return side == "red"


def _questions(db: Session, event, team_id) -> list[BlueQuestionOut]:
    """The questions this team answers about its own network; none for a red team."""
    if team_id not in blue.blue_teams(db, event.id):
        return []
    out = []
    for q in (db.query(EventObjective).filter(EventObjective.event_id == event.id, EventObjective.kind == blue.KIND)
              .order_by(EventObjective.created_at)):
        right = blue.answered(db, q.id, team_id)
        if right is None and not (q.shown and blue.answers_for(q, team_id)):
            continue
        out.append(BlueQuestionOut(id=q.id, question=q.question, points=float(q.points),
                                   earned=float(right.points) if right else None,
                                   answered_by=right.username if right else "",
                                   tries_left=blue.tries_left(db, q, team_id)))
    return out


@router.get("/my-objectives/{team_id}", response_model=MyObjectivesOut)
def my_objectives(event_id: UUID, team_id: UUID, db: Session = Depends(get_db), user=Depends(get_current_user)):
    event = _event_or_404(db, event_id)
    assert_can_read_event(user=user, org_id=event.org_id)
    defense = _defense(db, event)
    _member_of(db, event.id, team_id, user)
    can_submit = _may_submit(db, defense, team_id)
    out = MyObjectivesOut(can_submit=can_submit, tier_percents=[float(p) for p in defense.tier_percents],
                          tier_after_percent=float(defense.tier_after_percent), capture_by=defense.capture_by,
                          objectives=[], questions=_questions(db, event, team_id),
                          questions_open=defense.state in blue.OPEN_IN)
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
    for o in (db.query(EventObjective).filter(EventObjective.event_id == event.id, EventObjective.kind != blue.KIND)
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
    question = _objective(db, event, body.objective_id) if body.objective_id else None
    if question is not None and question.kind == blue.KIND:
        return _answer_blue(db, defense, question, body, request, user)
    if defense.state != "running":
        raise HTTPException(status_code=409, detail="The event is paused." if defense.state == "paused"
                            else "The event is not running.")
    if not _may_submit(db, defense, body.team_id):
        raise HTTPException(status_code=403, detail="Only red teams submit in this event.")
    if question is not None and not question.shown:
        raise HTTPException(status_code=404, detail="No such objective")
    try:
        row = svc.submit(db, defense, team=db.get(Team, body.team_id), user=user, typed=body.answer,
                         question_id=body.objective_id, address=request.client.host if request.client else "")
    except svc.TooFast:
        raise HTTPException(status_code=429, detail=f"At most {svc.TRIES_PER_MINUTE} tries a minute. Wait a little.")
    db.commit()
    return SubmitOut(outcome=row.outcome, message=MESSAGES[row.outcome], points=float(row.points), place=row.place)


def _answer_blue(db: Session, defense: EventDefense, question: EventObjective, body: SubmitIn, request: Request,
                 user) -> SubmitOut:
    if (body.team_id not in blue.blue_teams(db, defense.event_id) or not question.shown
            or not blue.answers_for(question, body.team_id)):
        raise HTTPException(status_code=404, detail="No such objective")
    if defense.state not in blue.OPEN_IN:
        raise HTTPException(status_code=409, detail="The event is paused." if defense.state == "paused"
                            else "The event has ended.")
    before = blue.tries_left(db, question, body.team_id)
    try:
        row = blue.submit(db, defense, question, team=db.get(Team, body.team_id), user=user, typed=body.answer,
                          address=request.client.host if request.client else "")
    except svc.TooFast:
        raise HTTPException(status_code=429, detail=f"At most {svc.TRIES_PER_MINUTE} tries a minute. Wait a little.")
    except blue.NoTriesLeft:
        raise HTTPException(status_code=409, detail=f"Your team has used its {blue.TRIES} tries at this question.")
    left = blue.tries_left(db, question, body.team_id)
    db.commit()
    if row.outcome == "captured":
        message = "Right!"
    elif row.outcome == "again":
        message = "Your team has already answered this one."
    elif left == before:
        message = "Your team already tried that one. It didn't cost a try."
    else:
        message = f"Not right. {left or 'No'} {'try' if left == 1 else 'tries'} left."
    return SubmitOut(outcome=row.outcome, message=message, points=float(row.points), tries_left=left)
