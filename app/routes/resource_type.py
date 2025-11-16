from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.models_bridge import ResourceType
from app.routes._utils import get_db

router = APIRouter(prefix="/api/v1/entities/resource_type", tags=["ResourceType"])

@router.get("/")
def read_resource_types(db: Session = Depends(get_db)):
    return db.query(ResourceType).all()

@router.put("/{resource_type_id}")
def update_resource_type(resource_type_id: str, update: dict, db: Session = Depends(get_db)):
    rt = db.query(ResourceType).filter(ResourceType.id == resource_type_id).first()
    if not rt:
        raise HTTPException(status_code=404, detail="ResourceType not found")
    for k, v in update.items():
        if hasattr(rt, k):
            setattr(rt, k, v)
    db.commit()
    db.refresh(rt)
    return rt

