from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.db import get_db
from app.schemas.target import TargetOut, TargetCreate, TargetUpdate
from app.crud import target as target_crud
from app.core.security import get_current_user, get_current_admin

router = APIRouter(prefix="/targets", tags=["Targets"])


# ---------------------------------------------------
# ADMIN: list all targets
# ---------------------------------------------------
@router.get("/", response_model=list[TargetOut], dependencies=[Depends(get_current_admin)])
def list_targets(skip: int = 0, limit: int = 100, db: Session = Depends(get_db)):
    return target_crud.get_targets(db, skip, limit)


# ---------------------------------------------------
# USER OR ADMIN: get target (read-only)
# ---------------------------------------------------
@router.get("/{target_id}", response_model=TargetOut)
def get_target(target_id: str, db: Session = Depends(get_db), user=Depends(get_current_user)):
    return target_crud.get_target(db, target_id)


# ---------------------------------------------------
# ADMIN: create target
# ---------------------------------------------------
@router.post("/", response_model=TargetOut, status_code=201, dependencies=[Depends(get_current_admin)])
def create_target(data: TargetCreate, db: Session = Depends(get_db)):
    return target_crud.create_target(db, data)


# ---------------------------------------------------
# ADMIN: update target
# ---------------------------------------------------
@router.put("/{target_id}", response_model=TargetOut, dependencies=[Depends(get_current_admin)])
def update_target(target_id: str, data: TargetUpdate, db: Session = Depends(get_db)):
    return target_crud.update_target(db, target_id, data)


# ---------------------------------------------------
# ADMIN: delete target
# ---------------------------------------------------
@router.delete("/{target_id}", dependencies=[Depends(get_current_admin)])
def delete_target(target_id: str, db: Session = Depends(get_db)):
    target_crud.delete_target(db, target_id)
    return {"detail": "Deleted"}
