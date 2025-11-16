from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db import get_db
from app.schemas.event import EventOut, EventCreate, EventUpdate
from app.crud import event as event_crud
from app.core.security import get_current_user, get_current_admin

router = APIRouter(prefix="/events", tags=["Events"])


# ---------------------------------------------------
# ADMIN: list all events
# ---------------------------------------------------
@router.get("/", response_model=list[EventOut], dependencies=[Depends(get_current_admin)])
def list_events(skip: int = 0, limit: int = 100, db: Session = Depends(get_db)):
    return event_crud.get_events(db, skip, limit)


# ---------------------------------------------------
# USER OR ADMIN: view event by ID
# ---------------------------------------------------
@router.get("/{event_id}", response_model=EventOut)
def get_event(
    event_id: str,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    # Normal users & admins can read events
    return event_crud.get_event(db, event_id)


# ---------------------------------------------------
# ADMIN: create event
# ---------------------------------------------------
@router.post("/", response_model=EventOut, status_code=201, dependencies=[Depends(get_current_admin)])
def create_event(data: EventCreate, db: Session = Depends(get_db)):
    return event_crud.create_event(db, data)


# ---------------------------------------------------
# ADMIN: update event
# ---------------------------------------------------
@router.put("/{event_id}", response_model=EventOut, dependencies=[Depends(get_current_admin)])
def update_event(event_id: str, data: EventUpdate, db: Session = Depends(get_db)):
    return event_crud.update_event(db, event_id, data)


# ---------------------------------------------------
# ADMIN: delete event
# ---------------------------------------------------
@router.delete("/{event_id}", dependencies=[Depends(get_current_admin)])
def delete_event(event_id: str, db: Session = Depends(get_db)):
    event_crud.delete_event(db, event_id)
    return {"detail": "Deleted"}
