# app/routes/event.py

from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.db import get_db
from app.models.event import Event
from app.schemas.event import EventOut, EventCreate, EventUpdate
from app.core.security import get_current_user, is_super_admin
from app.routes._event_guards import assert_can_read_event, assert_can_manage_event


router = APIRouter(
    prefix="/api/events",
    tags=["Events"],
)


# ============================================================
# LIST EVENTS
# event:read; results scoped to caller's org + platform (NULL-org) events.
# ============================================================
@router.get("", response_model=list[EventOut])
def list_events(
    skip: int = 0,
    limit: int = 100,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    # Any authenticated event:read holder may list; results are org-scoped below.
    assert_can_read_event(user=user, org_id=None)

    query = db.query(Event)

    if not is_super_admin(user):
        query = query.filter(
            (Event.org_id == user.org_id) | (Event.org_id.is_(None))
        )

    return (
        query.order_by(Event.created_at.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )


# ============================================================
# GET SINGLE EVENT
# ============================================================
@router.get("/{event_id}", response_model=EventOut)
def get_event(
    event_id: UUID,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    event = db.get(Event, event_id)
    if not event:
        raise HTTPException(status_code=404, detail="Event not found")
    assert_can_read_event(user=user, org_id=event.org_id)
    return event


# ============================================================
# CREATE EVENT
# ============================================================
@router.post("", response_model=EventOut, status_code=status.HTTP_201_CREATED)
def create_event(
    data: EventCreate,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    # Pre-generate the id so event:manage resolves against a real event context
    # (see _event_guards / resolve_capabilities pruning).
    new_id = uuid4()
    assert_can_manage_event(user=user, org_id=data.org_id, event_id=new_id)

    event = Event(
        id=new_id,
        name=data.name,
        description=data.description,
        start_time=data.start_time,
        end_time=data.end_time,
        phase=data.phase,
        mitre_technique_id=data.mitre_technique_id,
        mitre_tactic_id=data.mitre_tactic_id,
        is_active=data.is_active if data.is_active is not None else False,
        org_id=data.org_id,
    )

    db.add(event)
    db.commit()
    db.refresh(event)
    return event


# ============================================================
# UPDATE EVENT
# ============================================================
@router.put("/{event_id}", response_model=EventOut)
def update_event(
    event_id: UUID,
    data: EventUpdate,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    event = db.get(Event, event_id)
    if not event:
        raise HTTPException(status_code=404, detail="Event not found")

    assert_can_manage_event(user=user, org_id=event.org_id, event_id=event.id)

    for key, value in data.model_dump(exclude_unset=True).items():
        setattr(event, key, value)

    db.commit()
    db.refresh(event)
    return event


# ============================================================
# DELETE EVENT
# ============================================================
@router.delete("/{event_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_event(
    event_id: UUID,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    event = db.get(Event, event_id)
    if not event:
        raise HTTPException(status_code=404, detail="Event not found")

    assert_can_manage_event(user=user, org_id=event.org_id, event_id=event.id)

    db.delete(event)
    db.commit()
    return None
