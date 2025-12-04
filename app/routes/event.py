# app/routes/event.py

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Event
from app.schemas.event import EventOut, EventCreate, EventUpdate
from app.core.security import get_current_user, get_current_admin

router = APIRouter(
    prefix="/api/events",
    tags=["Events"],
)



# ---------------------------------------------------------
# LIST EVENTS
# ---------------------------------------------------------
@router.get("", response_model=list[EventOut], dependencies=[Depends(get_current_admin)])
def list_events(
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db),
):
    events = (
        db.query(Event)
        .order_by(Event.created_at.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )
    return events


# ---------------------------------------------------------
# GET SINGLE EVENT
# ---------------------------------------------------------
@router.get("/{event_id}", response_model=EventOut)
def get_event(
    event_id: str,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    event = db.query(Event).filter(Event.id == event_id).first()
    if not event:
        raise HTTPException(status_code=404, detail="Event not found")
    return event


# ---------------------------------------------------------
# CREATE EVENT
# ---------------------------------------------------------
@router.post("", response_model=EventOut, status_code=201, dependencies=[Depends(get_current_admin)])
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


# ---------------------------------------------------------
# UPDATE EVENT
# ---------------------------------------------------------
@router.put("/{event_id}", response_model=EventOut, dependencies=[Depends(get_current_admin)])
def update_event(
    event_id: str,
    data: EventUpdate,
    db: Session = Depends(get_db),
):
    event = db.query(Event).filter(Event.id == event_id).first()
    if not event:
        raise HTTPException(status_code=404, detail="Event not found")

    update_data = data.dict(exclude_unset=True)
    for key, value in update_data.items():
        setattr(event, key, value)

    db.commit()
    db.refresh(event)
    return event


# ---------------------------------------------------------
# DELETE EVENT
# ---------------------------------------------------------
@router.delete("/{event_id}", dependencies=[Depends(get_current_admin)])
def delete_event(
    event_id: str,
    db: Session = Depends(get_db),
):
    event = db.query(Event).filter(Event.id == event_id).first()
    if not event:
        raise HTTPException(status_code=404, detail="Event not found")

    db.delete(event)
    db.commit()
    return {"detail": "Deleted"}
