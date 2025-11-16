from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.models_bridge import ResourceGenerator
from app.routes._utils import get_db

router = APIRouter(prefix="/api/v1/entities/resource_generator", tags=["ResourceGenerator"])

@router.get("/")
def read_resource_generators(db: Session = Depends(get_db)):
    return db.query(ResourceGenerator).all()

@router.put("/{generator_id}")
def update_resource_generator(generator_id: str, update: dict, db: Session = Depends(get_db)):
    rg = db.query(ResourceGenerator).filter(ResourceGenerator.id == generator_id).first()
    if not rg:
        raise HTTPException(status_code=404, detail="ResourceGenerator not found")
    for k, v in update.items():
        if hasattr(rg, k):
            setattr(rg, k, v)
    db.commit()
    db.refresh(rg)
    return rg

