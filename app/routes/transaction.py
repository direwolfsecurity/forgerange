from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.models_bridge import Transaction
from app.routes._utils import get_db

router = APIRouter(prefix="/api/v1/entities/transaction", tags=["Transaction"])

@router.get("/")
def read_transactions(db: Session = Depends(get_db)):
    return db.query(Transaction).all()

@router.put("/{transaction_id}")
def update_transaction(transaction_id: str, update: dict, db: Session = Depends(get_db)):
    tx = db.query(Transaction).filter(Transaction.id == transaction_id).first()
    if not tx:
        raise HTTPException(status_code=404, detail="Transaction not found")
    for k, v in update.items():
        if hasattr(tx, k):
            setattr(tx, k, v)
    db.commit()
    db.refresh(tx)
    return tx

