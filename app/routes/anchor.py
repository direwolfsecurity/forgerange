from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.db import get_db
from app.schemas.anchor import AnchorOut, AnchorCreate, AnchorUpdate
from app.crud import anchor as anchor_crud
from app.core.security import get_current_user, get_current_admin

router = APIRouter(prefix="/anchors", tags=["Anchors"])


# ---------------------------------------------------
# ADMIN: list anchors
# ---------------------------------------------------
@router.get("/", response_model=list[AnchorOut], dependencies=[Depends(get_current_admin)])
def list_anchors(skip: int = 0, limit: int = 100, db: Session = Depends(get_db)):
    return anchor_crud.get_anchors(db, skip, limit)


# ---------------------------------------------------
# USER or ADMIN: read anchor
# ---------------------------------------------------
@router.get("/{anchor_id}", response_model=AnchorOut)
def get_anchor(anchor_id: str, db: Session = Depends(get_db), user=Depends(get_current_user)):
    return anchor_crud.get_anchor(db, anchor_id)


# ---------------------------------------------------
# ADMIN: create anchor
# ---------------------------------------------------
@router.post("/", response_model=AnchorOut, status_code=201, dependencies=[Depends(get_current_admin)])
def create_anchor(data: AnchorCreate, db: Session = Depends(get_db)):
    return anchor_crud.create_anchor(db, data)


# ---------------------------------------------------
# ADMIN: update anchor
# ---------------------------------------------------
@router.put("/{anchor_id}", response_model=AnchorOut, dependencies=[Depends(get_current_admin)])
def update_anchor(anchor_id: str, data: AnchorUpdate, db: Session = Depends(get_db)):
    return anchor_crud.update_anchor(db, anchor_id, data)


# ---------------------------------------------------
# ADMIN: delete anchor
# ---------------------------------------------------
@router.delete("/{anchor_id}", dependencies=[Depends(get_current_admin)])
def delete_anchor(anchor_id: str, db: Session = Depends(get_db)):
    anchor_crud.delete_anchor(db, anchor_id)
    return {"detail": "Deleted"}
