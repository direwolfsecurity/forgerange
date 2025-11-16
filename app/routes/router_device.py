from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.models_bridge import Router
from app.routes._utils import get_db

router = APIRouter(prefix="/api/v1/entities/router", tags=["Router"])

@router.get("/")
def read_routers(db: Session = Depends(get_db)):
    return db.query(Router).all()

@router.put("/{router_id}")
def update_router(router_id: str, update: dict, db: Session = Depends(get_db)):
    r = db.query(Router).filter(Router.id == router_id).first()
    if not r:
        raise HTTPException(status_code=404, detail="Router not found")
    for k, v in update.items():
        if hasattr(r, k):
            setattr(r, k, v)
    db.commit()
    db.refresh(r)
    return r

