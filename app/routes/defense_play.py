# app/routes/defense_play.py
#
# Defense events, the rest of the score besides the services:
#
#   red        What red did to each team: the Caldera red ledger
#              (range repo assets/red/caldera/tools/ledger-export.py) imported
#              by the white cell, plus hits the white cell types in. Each hit
#              that counts takes points off. Teams see only the total until
#              the event ends: in CCDC a team has to find red on its own.
#   injects    Business tasks the white cell releases to every team; each team
#              answers once (it can change the answer until it is scored) and
#              the white cell scores it.
#   incidents  A team's report of an attack it found. The white cell scores it
#              and can match it to a red hit.
#
# The white cell = whoever can manage the event. A team = its members.

from __future__ import annotations

import secrets
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.db import get_db
from app.models.defense import (
    EventDefense, EventIncidentReport, EventInject, EventInjectAnswer, EventRedFinding,
)
from app.models.team_member import TeamMember
from app.routes._event_guards import assert_can_read_event
from app.routes.defense import _can_manage, _defense, _event_or_404, _manage
from app.schemas.defense import (
    AnswerIn,
    IncidentIn,
    IncidentOut,
    InjectAnswerOut,
    InjectIn,
    InjectOut,
    InjectUpdate,
    RedFindingIn,
    RedFindingOut,
    RedFindingUpdate,
    RedImportIn,
    RedImportOut,
    ScoreIn,
)
from app.services import defense as score
from app.services.operations.admin_log import log_admin

router = APIRouter(prefix="/api/events/{event_id}/defense", tags=["Defense events"])


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _who(user):
    return getattr(user, "id", None)


def _team_names(db: Session, event_id) -> dict:
    return {t.id: t.name for t in score.event_teams(db, event_id)}


def _my_event_teams(db: Session, event_id, user) -> set:
    """The event teams this person is a member of."""
    ids = set(_team_names(db, event_id))
    if not ids:
        return set()
    rows = db.query(TeamMember.team_id).filter(TeamMember.user_id == _who(user), TeamMember.team_id.in_(ids))
    return {team_id for (team_id,) in rows}


def _member_of(db: Session, event_id, team_id, user) -> None:
    if team_id not in _my_event_teams(db, event_id, user):
        raise HTTPException(status_code=403, detail="You can only answer for your own team in this event.")


def _live(defense: EventDefense) -> None:
    if defense.state not in ("running", "paused"):
        raise HTTPException(status_code=409, detail="The event is not running.")


# ------------------------------------------------------------ red

def _finding_out(f: EventRedFinding) -> RedFindingOut:
    return RedFindingOut(id=f.id, team_id=f.team_id, team_name=f.team_name, happened_at=f.happened_at,
                         tactic=f.tactic, technique_id=f.technique_id, technique_name=f.technique_name,
                         target=f.target, ability=f.ability, operation=f.operation, source=f.source,
                         status=f.status, points=float(f.points), note=f.note)


@router.get("/red", response_model=list[RedFindingOut])
def list_red(event_id: UUID, db: Session = Depends(get_db), user=Depends(get_current_user)):
    """The white cell: every hit. A team, after the event ends: the hits on it."""
    event = _event_or_404(db, event_id)
    assert_can_read_event(user=user, org_id=event.org_id)
    row = _defense(db, event)
    query = db.query(EventRedFinding).filter(EventRedFinding.event_id == event.id)
    if not _can_manage(user, event):
        if row.state != "ended":
            raise HTTPException(status_code=403, detail="Red's actions are shown to teams after the event ends.")
        query = query.filter(EventRedFinding.team_id.in_(_my_event_teams(db, event.id, user)))
    return [_finding_out(f) for f in query.order_by(EventRedFinding.happened_at.desc())]


@router.post("/red/import", response_model=RedImportOut)
def import_red(event_id: UUID, body: RedImportIn, db: Session = Depends(get_db), user=Depends(get_current_user)):
    event = _event_or_404(db, event_id)
    _manage(user, event)
    row = _defense(db, event)
    if row.started_at is None:
        raise HTTPException(status_code=409, detail="Start the event first: only red's actions during it count.")
    result = score.import_ledger(db, row, [r.model_dump() for r in body.rows], actor_id=_who(user))
    log_admin(db, actor_id=_who(user), kind="defense.red_import", server="caldera", target=event.name,
              detail=f"Red ledger: {result.added} new hits, {result.already} already in, "
                     f"{result.not_a_hit} not hits, {result.outside_event} outside the event"
                     + (f", no team for {', '.join(result.no_team[:10])}" if result.no_team else ""))
    db.commit()
    return RedImportOut(added=result.added, already=result.already, not_a_hit=result.not_a_hit,
                        outside_event=result.outside_event, no_team=result.no_team)


@router.post("/red", response_model=RedFindingOut)
def add_red(event_id: UUID, body: RedFindingIn, db: Session = Depends(get_db), user=Depends(get_current_user)):
    event = _event_or_404(db, event_id)
    _manage(user, event)
    row = _defense(db, event)
    names = _team_names(db, event.id)
    if body.team_id not in names:
        raise HTTPException(status_code=422, detail="That team is not in this event.")
    at = body.happened_at or _now()
    finding = EventRedFinding(
        event_id=event.id, team_id=body.team_id, team_name=names[body.team_id], happened_at=at,
        technique_id=body.technique_id.strip(), technique_name=body.technique_name.strip(),
        target=body.target.strip(), source="white", status="counted", note=body.note.strip(),
        points=Decimal(str(body.points)) if body.points is not None else row.red_points,
        key="white:" + secrets.token_hex(16), created_by=_who(user),
    )
    db.add(finding)
    db.commit()
    return _finding_out(finding)


@router.put("/red/{finding_id}", response_model=RedFindingOut)
def update_red(event_id: UUID, finding_id: UUID, body: RedFindingUpdate, db: Session = Depends(get_db),
               user=Depends(get_current_user)):
    event = _event_or_404(db, event_id)
    _manage(user, event)
    finding = db.get(EventRedFinding, finding_id)
    if finding is None or finding.event_id != event.id:
        raise HTTPException(status_code=404, detail="No such red hit")
    if body.status is not None:
        finding.status = body.status
    if body.points is not None:
        finding.points = Decimal(str(body.points))
    if body.note is not None:
        finding.note = body.note.strip()
    db.commit()
    return _finding_out(finding)


# ------------------------------------------------------------ injects

def _answer_out(a: EventInjectAnswer, inject: EventInject, names: dict) -> InjectAnswerOut:
    late = bool(inject.due_at and a.submitted_at and a.submitted_at > inject.due_at)
    return InjectAnswerOut(id=a.id, team_id=a.team_id, team_name=names.get(a.team_id, ""), answer=a.answer,
                           submitted_at=a.submitted_at, late=late,
                           score=float(a.score) if a.score is not None else None, feedback=a.feedback)


def _inject_out(db: Session, inject: EventInject, names: dict, teams: Optional[set]) -> InjectOut:
    """teams None = the white cell (every answer); else only those teams' answers."""
    query = db.query(EventInjectAnswer).filter(EventInjectAnswer.inject_id == inject.id)
    if teams is not None:
        query = query.filter(EventInjectAnswer.team_id.in_(teams)) if teams else query.filter(False)
    answers = [_answer_out(a, inject, names) for a in query.order_by(EventInjectAnswer.submitted_at.asc())]
    return InjectOut(id=inject.id, title=inject.title, body=inject.body, points=float(inject.points),
                     released_at=inject.released_at, due_at=inject.due_at,
                     due_minutes=inject.due_minutes if teams is None else None, answers=answers)


def _inject(db: Session, event, inject_id: UUID) -> EventInject:
    inject = db.get(EventInject, inject_id)
    if inject is None or inject.event_id != event.id:
        raise HTTPException(status_code=404, detail="No such inject")
    return inject


@router.get("/injects", response_model=list[InjectOut])
def list_injects(event_id: UUID, db: Session = Depends(get_db), user=Depends(get_current_user)):
    """The white cell: every inject with every answer. A team: released injects and its own answers."""
    event = _event_or_404(db, event_id)
    assert_can_read_event(user=user, org_id=event.org_id)
    _defense(db, event)
    names = _team_names(db, event.id)
    manager = _can_manage(user, event)
    query = db.query(EventInject).filter(EventInject.event_id == event.id)
    if not manager:
        query = query.filter(EventInject.released_at.isnot(None))
    mine = None if manager else _my_event_teams(db, event.id, user)
    return [_inject_out(db, i, names, mine)
            for i in query.order_by(EventInject.released_at.asc().nullslast(), EventInject.created_at.asc())]


@router.post("/injects", response_model=InjectOut)
def add_inject(event_id: UUID, body: InjectIn, db: Session = Depends(get_db), user=Depends(get_current_user)):
    event = _event_or_404(db, event_id)
    _manage(user, event)
    _defense(db, event, create=True)
    inject = EventInject(event_id=event.id, title=body.title.strip(), body=body.body, created_by=_who(user),
                         points=Decimal(str(body.points)), due_minutes=body.due_minutes)
    db.add(inject)
    db.commit()
    return _inject_out(db, inject, _team_names(db, event.id), None)


@router.put("/injects/{inject_id}", response_model=InjectOut)
def update_inject(event_id: UUID, inject_id: UUID, body: InjectUpdate, db: Session = Depends(get_db),
                  user=Depends(get_current_user)):
    event = _event_or_404(db, event_id)
    _manage(user, event)
    inject = _inject(db, event, inject_id)
    if body.title is not None:
        inject.title = body.title.strip()
    if body.body is not None:
        inject.body = body.body
    if body.points is not None:
        inject.points = Decimal(str(body.points))
    if body.due_minutes is not None:
        inject.due_minutes = body.due_minutes
        if inject.released_at is not None:
            inject.due_at = inject.released_at + timedelta(minutes=body.due_minutes)
    db.commit()
    return _inject_out(db, inject, _team_names(db, event.id), None)


@router.post("/injects/{inject_id}/release", response_model=InjectOut)
def release_inject(event_id: UUID, inject_id: UUID, db: Session = Depends(get_db), user=Depends(get_current_user)):
    """Every team sees it now. The due time starts counting from here."""
    event = _event_or_404(db, event_id)
    _manage(user, event)
    _live(_defense(db, event))
    inject = _inject(db, event, inject_id)
    if inject.released_at is not None:
        raise HTTPException(status_code=409, detail="It is already out.")
    inject.released_at = _now()
    if inject.due_minutes:
        inject.due_at = inject.released_at + timedelta(minutes=inject.due_minutes)
    log_admin(db, actor_id=_who(user), kind="defense.inject", target=event.name, detail=f"Released: {inject.title}")
    db.commit()
    return _inject_out(db, inject, _team_names(db, event.id), None)


@router.delete("/injects/{inject_id}")
def delete_inject(event_id: UUID, inject_id: UUID, db: Session = Depends(get_db), user=Depends(get_current_user)):
    event = _event_or_404(db, event_id)
    _manage(user, event)
    inject = _inject(db, event, inject_id)
    if inject.released_at is not None:
        raise HTTPException(status_code=409, detail="It is already out: set its points to 0 instead.")
    db.delete(inject)
    db.commit()
    return {"deleted": True}


@router.put("/injects/{inject_id}/answer", response_model=InjectOut)
def answer_inject(event_id: UUID, inject_id: UUID, body: AnswerIn, db: Session = Depends(get_db),
                  user=Depends(get_current_user)):
    """A team's answer. It can change until the white cell scores it; after the due time it is marked late."""
    event = _event_or_404(db, event_id)
    _live(_defense(db, event))
    _member_of(db, event.id, body.team_id, user)
    inject = _inject(db, event, inject_id)
    if inject.released_at is None:
        raise HTTPException(status_code=404, detail="No such inject")
    ans = (db.query(EventInjectAnswer)
           .filter(EventInjectAnswer.inject_id == inject.id, EventInjectAnswer.team_id == body.team_id).first())
    if ans is not None and ans.score is not None:
        raise HTTPException(status_code=409, detail="The white cell has already scored your answer.")
    if ans is None:
        ans = EventInjectAnswer(inject_id=inject.id, team_id=body.team_id)
        db.add(ans)
    ans.answer, ans.submitted_by, ans.submitted_at = body.answer, _who(user), _now()
    db.commit()
    return _inject_out(db, inject, _team_names(db, event.id), {body.team_id})


@router.put("/injects/{inject_id}/answers/{answer_id}", response_model=InjectAnswerOut)
def score_answer(event_id: UUID, inject_id: UUID, answer_id: UUID, body: ScoreIn, db: Session = Depends(get_db),
                 user=Depends(get_current_user)):
    event = _event_or_404(db, event_id)
    _manage(user, event)
    inject = _inject(db, event, inject_id)
    ans = db.get(EventInjectAnswer, answer_id)
    if ans is None or ans.inject_id != inject.id:
        raise HTTPException(status_code=404, detail="No such answer")
    if body.score is not None and body.score > float(inject.points):
        raise HTTPException(status_code=422, detail=f"This inject is worth at most {float(inject.points):g}.")
    ans.score = Decimal(str(body.score)) if body.score is not None else None
    ans.feedback = body.feedback.strip()
    ans.scored_at = _now() if body.score is not None else None
    db.commit()
    return _answer_out(ans, inject, _team_names(db, event.id))


# ------------------------------------------------------------ incident reports

def _incident_out(r: EventIncidentReport, names: dict, defense: EventDefense, manager: bool) -> IncidentOut:
    return IncidentOut(id=r.id, team_id=r.team_id, team_name=names.get(r.team_id, ""), title=r.title,
                       detected_at=r.detected_at, target=r.target, technique_id=r.technique_id,
                       summary=r.summary, actions=r.actions, submitted_at=r.submitted_at,
                       score=float(r.score) if r.score is not None else None, max_points=float(defense.ir_points),
                       feedback=r.feedback, finding_id=r.finding_id if manager else None)


@router.get("/incidents", response_model=list[IncidentOut])
def list_incidents(event_id: UUID, db: Session = Depends(get_db), user=Depends(get_current_user)):
    event = _event_or_404(db, event_id)
    assert_can_read_event(user=user, org_id=event.org_id)
    row = _defense(db, event)
    manager = _can_manage(user, event)
    query = db.query(EventIncidentReport).filter(EventIncidentReport.event_id == event.id)
    if not manager:
        mine = _my_event_teams(db, event.id, user)
        query = query.filter(EventIncidentReport.team_id.in_(mine)) if mine else query.filter(False)
    names = _team_names(db, event.id)
    return [_incident_out(r, names, row, manager) for r in query.order_by(EventIncidentReport.submitted_at.desc())]


@router.post("/incidents", response_model=IncidentOut)
def add_incident(event_id: UUID, body: IncidentIn, db: Session = Depends(get_db), user=Depends(get_current_user)):
    event = _event_or_404(db, event_id)
    row = _defense(db, event)
    _live(row)
    _member_of(db, event.id, body.team_id, user)
    report = EventIncidentReport(event_id=event.id, team_id=body.team_id, title=body.title.strip(),
                                 detected_at=body.detected_at, target=body.target.strip(),
                                 technique_id=body.technique_id.strip().upper(), summary=body.summary,
                                 actions=body.actions, submitted_by=_who(user))
    db.add(report)
    db.commit()
    return _incident_out(report, _team_names(db, event.id), row, False)


@router.put("/incidents/{report_id}", response_model=IncidentOut)
def score_incident(event_id: UUID, report_id: UUID, body: ScoreIn, db: Session = Depends(get_db),
                   user=Depends(get_current_user)):
    event = _event_or_404(db, event_id)
    _manage(user, event)
    row = _defense(db, event)
    report = db.get(EventIncidentReport, report_id)
    if report is None or report.event_id != event.id:
        raise HTTPException(status_code=404, detail="No such incident report")
    if body.score is not None and body.score > float(row.ir_points):
        raise HTTPException(status_code=422, detail=f"An incident report is worth at most {float(row.ir_points):g}.")
    if body.finding_id is not None:
        finding = db.get(EventRedFinding, body.finding_id)
        if finding is None or finding.event_id != event.id or finding.team_id != report.team_id:
            raise HTTPException(status_code=422, detail="That red hit is not on this team.")
    report.finding_id = body.finding_id
    report.score = Decimal(str(body.score)) if body.score is not None else None
    report.feedback = body.feedback.strip()
    report.scored_at = _now() if body.score is not None else None
    db.commit()
    return _incident_out(report, _team_names(db, event.id), row, True)
