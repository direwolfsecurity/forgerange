from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.models_bridge import TeamResourceInventory
from app.routes._utils import get_db

router = APIRouter(prefix="/api/v1/entities/team_resource_inventory", tags=["TeamResourceInventory"])

@router.get("/")
def read_inventories(db: Session = Depends(get_db)):
    return db.query(TeamResourceInventory).all()

@router.put("/{inventory_id}")
def update_inventory(inventory_id: str, update: dict, db: Session = Depends(get_db)):
    inv = db.query(TeamResourceInventory).filter(TeamResourceInventory.id == inventory_id).first()
    if not inv:
        raise HTTPException(status_code=404, detail="Inventory not found")
    for k, v in update.items():
        if hasattr(inv, k):
            setattr(inv, k, v)
    db.commit()
    db.refresh(inv)
    return inv

