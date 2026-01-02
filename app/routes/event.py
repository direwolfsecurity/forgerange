# app/routes/event.py

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.db import get_db
from app.models.event import Event
from app.schemas.event import EventOut, EventCreate, EventUpdate
from app.core.security import get_current_admin


router = APIRouter(
    prefix="/api/events",
    tags=["Events"],
    dependencies=[Depends(get_current_admin)],
)


# ============================================================
# LIST EVENTS
# ============================================================
@router.get("", response_model=list[EventOut])
def list_events(
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db),
):
    return (
        db.query(Event)
        .order_by(Event.created_at.desc())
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
    db: Session = Depends(get_db),
):
    event = db.get(Event, event_id)
    if not event:
        raise HTTPException(status_code=404, detail="Event not found")
    return event


# ============================================================
# CREATE EVENT
# ============================================================
@router.post("", response_model=EventOut, status_code=status.HTTP_201_CREATED)
def create_event(
    data: EventCreate,
    db: Session = Depends(get_db),
):
    event = Event(
        name=data.name,
        description=data.description,
        start_time=data.start_time,
        end_time=data.end_time,
        phase=data.phase,
        mitre_technique_id=data.mitre_technique_id,
        mitre_tactic_id=data.mitre_tactic_id,
        is_active=data.is_active if data.is_active is not None else False,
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
    db: Session = Depends(get_db),
):
    event = db.get(Event, event_id)
    if not event:
        raise HTTPException(status_code=404, detail="Event not found")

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
    db: Session = Depends(get_db),
):
    event = db.get(Event, event_id)
    if not event:
        raise HTTPException(status_code=404, detail="Event not found")

    db.delete(event)
    db.commit()
    return None
