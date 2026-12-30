# app/routes/event_teams.py
#
# Event <-> Team enrollment. Teams are first-class event members.
# Enforcement (via shared _event_guards + the secured capability helper):
#   - manage ops (enroll/update/remove) require event:manage on the event
#     (platform events → super_admin only).
#   - for an org-scoped event, the team must belong to the event's org
#     (same-org teams only); platform events may enroll cross-org teams.

from __future__ import annotations

from typing import List
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.db import get_db
from app.core.security import get_current_user
from app.routes._event_guards import assert_can_read_event, assert_can_manage_event
from app.models.defense import EventDefense
from app.models.event import Event
from app.models.team import Team
from app.models.event_team import EventTeam
from app.models.objective import EventObjective
from app.schemas.event_team import (
    EventTeamCreate,
    EventTeamUpdate,
    EventTeamOut,
)

router = APIRouter(
    prefix="/api/events",
    tags=["Event Teams"],
)


def _load_event(db: Session, event_id: UUID) -> Event:
    event = db.get(Event, event_id)
    if not event:
        raise HTTPException(status_code=404, detail="Event not found")
    return event


@router.get("/{event_id}/teams", response_model=List[EventTeamOut])
def list_event_teams(
    event_id: UUID,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    event = _load_event(db, event_id)
    assert_can_read_event(user=user, org_id=event.org_id)

    return (
        db.query(EventTeam)
        .filter(EventTeam.event_id == event_id)
        .order_by(EventTeam.joined_at.asc())
        .all()
    )


@router.post(
    "/{event_id}/teams",
    response_model=EventTeamOut,
    status_code=status.HTTP_201_CREATED,
)
def enroll_team(
    event_id: UUID,
    payload: EventTeamCreate,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    event = _load_event(db, event_id)
    assert_can_manage_event(user=user, org_id=event.org_id, event_id=event.id)

    team = db.get(Team, payload.team_id)
    if not team:
        raise HTTPException(status_code=404, detail="Team not found")

    # Org-scoped event: only same-org teams. Platform event (org_id None) may
    # enroll teams from any org (manage already required super_admin).
    if event.org_id is not None and team.org_id != event.org_id:
        raise HTTPException(
            status_code=400,
            detail="Team must belong to the event's organization",
        )

    existing = (
        db.query(EventTeam)
        .filter(
            EventTeam.event_id == event_id,
            EventTeam.team_id == payload.team_id,
        )
        .first()
    )
    if existing:
        raise HTTPException(
            status_code=409,
            detail="Team is already enrolled in this event",
        )

    et = EventTeam(
        event_id=event_id,
        team_id=payload.team_id,
        status=payload.status,
        seed=payload.seed,
        bracket_position=payload.bracket_position,
    )
    db.add(et)
    db.commit()
    db.refresh(et)
    return et


@router.put("/{event_id}/teams/{team_id}", response_model=EventTeamOut)
def update_event_team(
    event_id: UUID,
    team_id: UUID,
    payload: EventTeamUpdate,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    event = _load_event(db, event_id)
    assert_can_manage_event(user=user, org_id=event.org_id, event_id=event.id)

    et = (
        db.query(EventTeam)
        .filter(EventTeam.event_id == event_id, EventTeam.team_id == team_id)
        .first()
    )
    if not et:
        raise HTTPException(status_code=404, detail="Enrollment not found")

    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(et, field, value)

    db.commit()
    db.refresh(et)
    return et


@router.delete(
    "/{event_id}/teams/{team_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def remove_event_team(
    event_id: UUID,
    team_id: UUID,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    event = _load_event(db, event_id)
    assert_can_manage_event(user=user, org_id=event.org_id, event_id=event.id)

    et = (
        db.query(EventTeam)
        .filter(EventTeam.event_id == event_id, EventTeam.team_id == team_id)
        .first()
    )
    if not et:
        raise HTTPException(status_code=404, detail="Enrollment not found")

    defense = db.get(EventDefense, event.id)
    if defense is not None and defense.state != "setup":
        raise HTTPException(status_code=409, detail="The event has started: its teams can't be removed.")
    if db.query(EventObjective.id).filter(EventObjective.event_id == event_id,
                                          EventObjective.team_id == team_id).first():
        raise HTTPException(status_code=409, detail="This team still has flags or questions in the event. "
                                                    "Remove those first, under Defense scoring.")

    db.delete(et)
    db.commit()
    return None
