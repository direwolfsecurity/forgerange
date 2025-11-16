from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.models_bridge import Challenge
from app.routes._utils import get_db

router = APIRouter(prefix="/api/v1/entities/challenge", tags=["Challenge"])

@router.get("/")
def read_challenges(db: Session = Depends(get_db)):
    return db.query(Challenge).all()

@router.put("/{challenge_id}")
def update_challenge(challenge_id: str, update: dict, db: Session = Depends(get_db)):
    challenge = db.query(Challenge).filter(Challenge.id == challenge_id).first()
    if not challenge:
        raise HTTPException(status_code=404, detail="Challenge not found")
    for k, v in update.items():
        if hasattr(challenge, k):
            setattr(challenge, k, v)
    db.commit()
    db.refresh(challenge)
    return challenge

