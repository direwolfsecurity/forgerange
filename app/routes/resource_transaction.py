from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.models_bridge import ResourceTransaction
from app.routes._utils import get_db

router = APIRouter(prefix="/api/v1/entities/resource_transaction", tags=["ResourceTransaction"])

@router.get("/")
def read_resource_transactions(db: Session = Depends(get_db)):
    return db.query(ResourceTransaction).all()

@router.put("/{resource_transaction_id}")
def update_resource_transaction(resource_transaction_id: str, update: dict, db: Session = Depends(get_db)):
    rt = db.query(ResourceTransaction).filter(ResourceTransaction.id == resource_transaction_id).first()
    if not rt:
        raise HTTPException(status_code=404, detail="ResourceTransaction not found")
    for k, v in update.items():
        if hasattr(rt, k):
            setattr(rt, k, v)
    db.commit()
    db.refresh(rt)
    return rt

