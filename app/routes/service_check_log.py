from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.models_bridge import ServiceCheckLog
from app.routes._utils import get_db

router = APIRouter(prefix="/api/v1/entities/service_check_log", tags=["ServiceCheckLog"])

@router.get("/")
def read_logs(db: Session = Depends(get_db)):
    return db.query(ServiceCheckLog).order_by(ServiceCheckLog.created_at.desc()).limit(100).all()

@router.put("/{log_id}")
def update_log(log_id: str, update: dict, db: Session = Depends(get_db)):
    log = db.query(ServiceCheckLog).filter(ServiceCheckLog.id == log_id).first()
    if not log:
        raise HTTPException(status_code=404, detail="ServiceCheckLog not found")
    for k, v in update.items():
        if hasattr(log, k):
            setattr(log, k, v)
    db.commit()
    db.refresh(log)
    return log

