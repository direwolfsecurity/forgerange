from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.models_bridge import BankAccount
from app.routes._utils import get_db

router = APIRouter(prefix="/api/v1/entities/bank_account", tags=["BankAccount"])

@router.get("/")
def read_bank_accounts(db: Session = Depends(get_db)):
    return db.query(BankAccount).all()

@router.put("/{account_id}")
def update_bank_account(account_id: str, update: dict, db: Session = Depends(get_db)):
    acct = db.query(BankAccount).filter(BankAccount.id == account_id).first()
    if not acct:
        raise HTTPException(status_code=404, detail="BankAccount not found")
    for k, v in update.items():
        if hasattr(acct, k):
            setattr(acct, k, v)
    db.commit()
    db.refresh(acct)
    return acct

