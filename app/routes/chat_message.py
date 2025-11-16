from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.models_bridge import ChatMessage
from app.routes._utils import get_db

router = APIRouter(prefix="/api/v1/entities/chat_message", tags=["ChatMessage"])

@router.get("/")
def read_messages(db: Session = Depends(get_db)):
    return db.query(ChatMessage).order_by(ChatMessage.created_at.desc()).limit(100).all()

@router.put("/{message_id}")
def update_message(message_id: str, update: dict, db: Session = Depends(get_db)):
    msg = db.query(ChatMessage).filter(ChatMessage.id == message_id).first()
    if not msg:
        raise HTTPException(status_code=404, detail="ChatMessage not found")
    for k, v in update.items():
        if hasattr(msg, k):
            setattr(msg, k, v)
    db.commit()
    db.refresh(msg)
    return msg

