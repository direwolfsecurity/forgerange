from sqlalchemy.orm import Session
from fastapi import HTTPException
from app.models.base_models import Event
from app.schemas.event import EventCreate, EventUpdate

def get_event(db: Session, event_id: str):
    event = db.query(Event).filter(Event.id == event_id).first()
    if not event:
        raise HTTPException(status_code=404, detail="Event not found")
    return event

def get_events(db: Session, skip: int = 0, limit: int = 100):
    return db.query(Event).order_by(Event.created_at.desc()).offset(skip).limit(limit).all()

def create_event(db: Session, data: EventCreate):
    db_event = Event(
        name=data.name,
        description=data.description,
        start_time=data.start_time,
        end_time=data.end_time,
        phase=data.phase,
        mitre_technique_id=data.mitre_technique_id,
        mitre_tactic_id=data.mitre_tactic_id,
        is_active=data.is_active,
    )
    db.add(db_event)
    db.commit()
    db.refresh(db_event)
    return db_event

def update_event(db: Session, event_id: str, data: EventUpdate):
    event = get_event(db, event_id)

    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(event, field, value)

    db.commit()
    db.refresh(event)
    return event

def delete_event(db: Session, event_id: str):
    event = get_event(db, event_id)
    db.delete(event)
    db.commit()
    return True
