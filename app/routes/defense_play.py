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
    EventBeaconPing, EventDefense, EventIncidentReport, EventInject, EventInjectAnswer, EventRedAgent,
    EventRedFinding,
)
from app.models.event_team import EventTeam
from app.models.team_member import TeamMember
from app.models.user import User
from app.routes._event_guards import assert_can_read_event
from app.routes.defense import _can_manage, _defense, _defense_to_read, _event_or_404, _manage
from app.schemas.defense import (
    AnswerIn,
    IncidentIn,
    IncidentOut,
    InjectAnswerOut,
    InjectIn,
    InjectOut,
    InjectUpdate,
    BeaconBoxOut,
    ClaimIn,
    MyRedOut,
    RedAgentIn,
    RedAgentOut,
    RedFindingIn,
    RedFindingOut,
    RedFindingUpdate,
    SideIn,
    SideOut,
    RedImportIn,
    RedImportOut,
    ScoreIn,
)
from app.config import settings
from app.services import defense as score
from app.services import red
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

def _finding_out(f: EventRedFinding, red_names: Optional[dict] = None) -> RedFindingOut:
    red_name = (red_names or {}).get(f.red_team_id, "") if f.red_team_id else ""
    return RedFindingOut(id=f.id, team_id=f.team_id, team_name=f.team_name, happened_at=f.happened_at,
                         tactic=f.tactic, technique_id=f.technique_id, technique_name=f.technique_name,
                         target=f.target, ability=f.ability, operation=f.operation, source=f.source,
                         status=f.status, points=float(f.points), note=f.note,
                         red_team_id=f.red_team_id, red_team_name=red_name)


@router.get("/red", response_model=list[RedFindingOut])
def list_red(event_id: UUID, db: Session = Depends(get_db), user=Depends(get_current_user)):
    """The white cell: every hit. A team, after the event ends: the hits on it."""
    event = _event_or_404(db, event_id)
    assert_can_read_event(user=user, org_id=event.org_id)
    manager = _can_manage(user, event)
    row = _defense_to_read(db, event, manager)
    query = db.query(EventRedFinding).filter(EventRedFinding.event_id == event.id)
    if not manager:
        if row.state != "ended":
            raise HTTPException(status_code=403, detail="Red's actions are shown to teams after the event ends.")
        query = query.filter(EventRedFinding.team_id.in_(_my_event_teams(db, event.id, user)))
    red_names = _team_names(db, event.id)
    return [_finding_out(f, red_names) for f in query.order_by(EventRedFinding.happened_at.desc())]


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


# ------------------------------------------------------------ red/blue sides

@router.get("/sides", response_model=list[SideOut])
def list_sides(event_id: UUID, db: Session = Depends(get_db), user=Depends(get_current_user)):
    event = _event_or_404(db, event_id)
    assert_can_read_event(user=user, org_id=event.org_id)
    _defense_to_read(db, event, _can_manage(user, event))
    names = _team_names(db, event.id)
    rows = db.query(EventTeam).filter(EventTeam.event_id == event.id)
    return [SideOut(team_id=et.team_id, name=names.get(et.team_id, ""), side=et.side)
            for et in rows if et.team_id in names]


@router.put("/sides/{team_id}", response_model=SideOut)
def set_side(event_id: UUID, team_id: UUID, body: SideIn, db: Session = Depends(get_db),
             user=Depends(get_current_user)):
    event = _event_or_404(db, event_id)
    _manage(user, event)
    existing = db.get(EventDefense, event.id)
    if existing is not None and existing.state == "ended":
        raise HTTPException(status_code=409, detail="The event has ended: sides are locked.")
    et = (db.query(EventTeam)
          .filter(EventTeam.event_id == event.id, EventTeam.team_id == team_id).first())
    if et is None:
        raise HTTPException(status_code=404, detail="That team is not in this event.")
    et.side = body.side
    db.commit()
    names = _team_names(db, event.id)
    return SideOut(team_id=team_id, name=names.get(team_id, ""), side=et.side)


# ------------------------------------------------------------ red agents (tokens)

def _agent_out(db: Session, agent: EventRedAgent, names: dict) -> RedAgentOut:
    user_name = ""
    if agent.user_id:
        u = db.get(User, agent.user_id)
        user_name = (getattr(u, "display_name", None) or getattr(u, "username", "")) if u else ""
    boxes = db.query(EventBeaconPing).filter(EventBeaconPing.agent_id == agent.id).all()
    return RedAgentOut(id=agent.id, red_team_id=agent.red_team_id,
                       team_name=names.get(agent.red_team_id, ""), handle=agent.handle,
                       token=agent.token, user_id=agent.user_id, user_name=user_name,
                       boxes=len(boxes), owned=sum(1 for b in boxes if b.blue_team_id))


@router.get("/red-agents", response_model=list[RedAgentOut])
def list_red_agents(event_id: UUID, db: Session = Depends(get_db), user=Depends(get_current_user)):
    """The white cell: every red token in this event."""
    event = _event_or_404(db, event_id)
    _manage(user, event)
    names = _team_names(db, event.id)
    rows = db.query(EventRedAgent).filter(EventRedAgent.event_id == event.id).order_by(EventRedAgent.handle)
    return [_agent_out(db, a, names) for a in rows]


@router.post("/red-agents", response_model=RedAgentOut)
def add_red_agent(event_id: UUID, body: RedAgentIn, db: Session = Depends(get_db),
                  user=Depends(get_current_user)):
    event = _event_or_404(db, event_id)
    _manage(user, event)
    _defense(db, event, create=True)
    et = (db.query(EventTeam)
          .filter(EventTeam.event_id == event.id, EventTeam.team_id == body.red_team_id).first())
    if et is None:
        raise HTTPException(status_code=422, detail="That team is not in this event.")
    if et.side != "red":
        raise HTTPException(status_code=422, detail="Make the team red first, then give it a token.")
    agent = EventRedAgent(event_id=event.id, red_team_id=body.red_team_id, user_id=body.user_id,
                          handle=body.handle.strip(), token=red.new_token(), created_by=_who(user))
    db.add(agent)
    db.commit()
    return _agent_out(db, agent, _team_names(db, event.id))


@router.delete("/red-agents/{agent_id}")
def delete_red_agent(event_id: UUID, agent_id: UUID, db: Session = Depends(get_db),
                     user=Depends(get_current_user)):
    event = _event_or_404(db, event_id)
    _manage(user, event)
    agent = db.get(EventRedAgent, agent_id)
    if agent is None or agent.event_id != event.id:
        raise HTTPException(status_code=404, detail="No such red token")
    db.delete(agent)
    db.commit()
    return {"ok": True}


# ------------------------------------------------------------ a red player's own view

@router.get("/my-red", response_model=MyRedOut)
def my_red(event_id: UUID, db: Session = Depends(get_db), user=Depends(get_current_user)):
    """A red player: their own tokens, the boxes they own, and the beacon URL."""
    event = _event_or_404(db, event_id)
    assert_can_read_event(user=user, org_id=event.org_id)
    _defense(db, event)
    mine = _my_event_teams(db, event.id, user)
    names = _team_names(db, event.id)
    agents = (db.query(EventRedAgent)
              .filter(EventRedAgent.event_id == event.id, EventRedAgent.red_team_id.in_(mine or [None]))
              .order_by(EventRedAgent.handle).all())
    agent_ids = [a.id for a in agents]
    boxes = []
    if agent_ids:
        for b in (db.query(EventBeaconPing)
                  .filter(EventBeaconPing.agent_id.in_(agent_ids))
                  .order_by(EventBeaconPing.last_seen.desc())):
            boxes.append(BeaconBoxOut(
                box_host=b.box_host, box_address=b.box_address, privilege=b.privilege,
                blue_team_name=names.get(b.blue_team_id, "") if b.blue_team_id else "",
                first_seen=b.first_seen, last_seen=b.last_seen, pings=b.pings))
    return MyRedOut(beacon_url=settings.BEACON_URL,
                    agents=[_agent_out(db, a, names) for a in agents], boxes=boxes)


@router.post("/claims", response_model=RedFindingOut)
def submit_claim(event_id: UUID, body: ClaimIn, db: Session = Depends(get_db),
                 user=Depends(get_current_user)):
    """A red player claims a king-of-the-hill marker on a blue team. It waits for
    the white cell to sign it off."""
    event = _event_or_404(db, event_id)
    assert_can_read_event(user=user, org_id=event.org_id)
    row = _defense(db, event)
    _live(row)
    agent = db.get(EventRedAgent, body.agent_id)
    if agent is None or agent.event_id != event.id:
        raise HTTPException(status_code=404, detail="No such red token")
    _member_of(db, event.id, agent.red_team_id, user)
    try:
        finding = red.submit_claim(db, row, agent, body.blue_team_id, body.target, body.note)
    except red.RedError as err:
        raise HTTPException(status_code=422, detail=str(err))
    return _finding_out(finding, _team_names(db, event.id))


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
    manager = _can_manage(user, event)
    _defense_to_read(db, event, manager)
    names = _team_names(db, event.id)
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
                       feedback=r.feedback, finding_id=r.finding_id if manager else None,
                       alert_id=r.alert_id if manager else None)


@router.get("/incidents", response_model=list[IncidentOut])
def list_incidents(event_id: UUID, db: Session = Depends(get_db), user=Depends(get_current_user)):
    event = _event_or_404(db, event_id)
    assert_can_read_event(user=user, org_id=event.org_id)
    manager = _can_manage(user, event)
    row = _defense_to_read(db, event, manager)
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
    score_value = Decimal(str(body.score)) if body.score is not None else None
    if body.finding_id is not None:
        finding = db.get(EventRedFinding, body.finding_id)
        if finding is None or finding.event_id != event.id or finding.team_id != report.team_id:
            raise HTTPException(status_code=422, detail="That red hit is not on this team.")
        # Win-back: a correct, signed report wins the team back winback_percent
        # of the hit it caught. If the white cell gave no score of its own, use
        # that; the win-back is not capped by ir_points.
        if score_value is None:
            lost = finding.blue_points if finding.blue_points is not None else finding.points
            score_value = (lost * row.winback_percent / Decimal("100")).quantize(Decimal("0.01"))
    if score_value is not None and body.finding_id is None and score_value > row.ir_points:
        raise HTTPException(status_code=422, detail=f"An incident report is worth at most {float(row.ir_points):g}.")
    report.finding_id = body.finding_id
    report.score = score_value
    report.feedback = body.feedback.strip()
    report.scored_at = _now() if score_value is not None else None
    db.commit()
    return _incident_out(report, _team_names(db, event.id), row, True)
