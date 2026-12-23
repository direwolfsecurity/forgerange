# app/routes/defense_timeline.py
#
# The defense event timeline: one line of time per blue team (checker
# results, red hits, red beacons, range sensor alerts, incident reports).
#
#   white cell   any team, any time; opening it copies new range sensor
#                alerts (at most once a minute)
#   a team       its own line, after the event ends (in CCDC a team has to
#                find red on its own while it runs)
#
# The white cell can also match an incident report to a sensor alert, as the
# report's proof.

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.db import get_db
from app.models.defense import EventIncidentReport, EventSensorAlert
from app.models.event_team import EventTeam
from app.routes._event_guards import assert_can_read_event
from app.routes.defense import _can_manage, _defense, _event_or_404, _manage
from app.routes.defense_play import _my_event_teams
from app.schemas.timeline import (
    IncidentAlertIn, SensorAlertOut, SensorStateOut, TimelineEntryOut, TimelineOut, TimelineTeamOut,
)
from app.services import defense as score
from app.services import event_timeline, range_sensor

router = APIRouter(prefix="/api/events/{event_id}/defense", tags=["Defense events"])


def _blue_teams(db: Session, event_id) -> dict:
    """{team_id: name} for the event's blue teams, by name."""
    sides = {et.team_id: et.side for et in db.query(EventTeam).filter(EventTeam.event_id == event_id)}
    return {t.id: t.name for t in score.event_teams(db, event_id) if sides.get(t.id, "blue") == "blue"}


def _pull_if_due(db: Session, defense, teams: dict) -> None:
    if range_sensor.due(defense):
        range_sensor.pull(db, defense, teams)
        db.commit()


@router.get("/timeline", response_model=TimelineOut)
def timeline(event_id: UUID, team_id: Optional[UUID] = None, db: Session = Depends(get_db),
             user=Depends(get_current_user)):
    event = _event_or_404(db, event_id)
    assert_can_read_event(user=user, org_id=event.org_id)
    defense = _defense(db, event)
    manager = _can_manage(user, event)
    teams = _blue_teams(db, event.id)
    if manager:
        visible = teams
    else:
        if defense.state != "ended":
            raise HTTPException(status_code=403, detail="Your team's timeline opens when the event ends.")
        mine = _my_event_teams(db, event.id, user)
        visible = {k: v for k, v in teams.items() if k in mine}
    if not visible:
        raise HTTPException(status_code=404, detail="No blue team to show.")
    if team_id is None:
        team_id = next(iter(visible))
    if team_id not in visible:
        raise HTTPException(status_code=403, detail="That team's timeline is not yours to see.")
    _pull_if_due(db, defense, teams)
    entries, cut = event_timeline.build(db, event.id, team_id)
    nets = range_sensor.team_networks(db, [team_id]).get(team_id, [])
    return TimelineOut(
        team_id=team_id, team_name=visible[team_id], state=defense.state, manager=manager,
        teams=[TimelineTeamOut(id=k, name=v) for k, v in visible.items()],
        sensor=SensorStateOut(configured=range_sensor.configured(),
                              error=defense.sensor_error if manager else "",
                              pulled_until=defense.sensor_pulled_until, networks=nets),
        entries=[TimelineEntryOut(**e.__dict__) for e in entries], cut=cut,
    )


@router.post("/timeline/pull", response_model=SensorStateOut)
def pull_now(event_id: UUID, db: Session = Depends(get_db), user=Depends(get_current_user)):
    """The white cell: copy new range sensor alerts now (not before a minute since the last time)."""
    event = _event_or_404(db, event_id)
    _manage(user, event)
    defense = _defense(db, event)
    if not range_sensor.configured():
        raise HTTPException(status_code=409, detail="No range sensor is set. Put FORGERANGE_RANGE_SENSOR_URL "
                                                    "and FORGERANGE_RANGE_SENSOR_TOKEN in ForgeRange's .env.")
    if defense.started_at is None:
        raise HTTPException(status_code=409, detail="The event has not started.")
    _pull_if_due(db, defense, _blue_teams(db, event.id))
    return SensorStateOut(configured=True, error=defense.sensor_error, pulled_until=defense.sensor_pulled_until)


@router.get("/sensor-alerts", response_model=list[SensorAlertOut])
def sensor_alerts(event_id: UUID, team_id: UUID, around: Optional[datetime] = None, minutes: int = 30,
                  db: Session = Depends(get_db), user=Depends(get_current_user)):
    """The white cell: a team's alerts near a time (to match an incident report to one)."""
    event = _event_or_404(db, event_id)
    _manage(user, event)
    minutes = max(1, min(minutes, 24 * 60))
    query = db.query(EventSensorAlert).filter(EventSensorAlert.event_id == event.id,
                                              EventSensorAlert.team_id == team_id)
    if around is not None:
        if around.tzinfo is None:
            around = around.replace(tzinfo=timezone.utc)
        span = timedelta(minutes=minutes)
        query = query.filter(EventSensorAlert.at >= around - span, EventSensorAlert.at <= around + span)
    rows = query.order_by(EventSensorAlert.at.asc()).limit(500).all()
    return [SensorAlertOut(id=a.id, team_id=a.team_id, at=a.at, sid=a.sid, signature=a.signature,
                           category=a.category, severity=a.severity, src=a.src, sport=a.sport, dst=a.dst,
                           dport=a.dport, proto=a.proto) for a in rows]


@router.put("/incidents/{report_id}/alert")
def link_alert(event_id: UUID, report_id: UUID, body: IncidentAlertIn, db: Session = Depends(get_db),
               user=Depends(get_current_user)):
    """The white cell: the sensor alert that proves an incident report (or none)."""
    event = _event_or_404(db, event_id)
    _manage(user, event)
    report = db.get(EventIncidentReport, report_id)
    if report is None or report.event_id != event.id:
        raise HTTPException(status_code=404, detail="No such incident report")
    if body.alert_id is not None:
        alert = db.get(EventSensorAlert, body.alert_id)
        if alert is None or alert.event_id != event.id or alert.team_id != report.team_id:
            raise HTTPException(status_code=422, detail="That alert is not on this team.")
    report.alert_id = body.alert_id
    db.commit()
    return {"id": str(report.id), "alert_id": str(report.alert_id) if report.alert_id else None}
