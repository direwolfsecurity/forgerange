from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.models_bridge import Submission
from app.routes._utils import get_db

router = APIRouter(prefix="/api/v1/entities/submission", tags=["Submission"])

@router.get("/")
def read_submissions(db: Session = Depends(get_db)):
    return db.query(Submission).all()

@router.put("/{submission_id}")
def update_submission(submission_id: str, update: dict, db: Session = Depends(get_db)):
    sub = db.query(Submission).filter(Submission.id == submission_id).first()
    if not sub:
        raise HTTPException(status_code=404, detail="Submission not found")
    for k, v in update.items():
        if hasattr(sub, k):
            setattr(sub, k, v)
    db.commit()
    db.refresh(sub)
    return sub

