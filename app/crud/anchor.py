from sqlalchemy.orm import Session
from fastapi import HTTPException
from app.models.base_models import Anchor
from app.schemas.anchor import AnchorCreate, AnchorUpdate

def get_anchor(db: Session, anchor_id: str):
    anchor = db.query(Anchor).filter(Anchor.id == anchor_id).first()
    if not anchor:
        raise HTTPException(status_code=404, detail="Anchor not found")
    return anchor


def get_anchors(db: Session, skip: int = 0, limit: int = 100):
    return db.query(Anchor).order_by(Anchor.created_at.desc()).offset(skip).limit(limit).all()


def create_anchor(db: Session, data: AnchorCreate):
    db_anchor = Anchor(
        target_id=data.target_id,
        name=data.name,
        description=data.description,
        points=data.points,
        cvss_weight=data.cvss_weight,
        mitre_technique_id=data.mitre_technique_id,
        mitre_tactic_id=data.mitre_tactic_id,
    )
    db.add(db_anchor)
    db.commit()
    db.refresh(db_anchor)
    return db_anchor


def update_anchor(db: Session, anchor_id: str, data: AnchorUpdate):
    anchor = get_anchor(db, anchor_id)

    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(anchor, field, value)

    db.commit()
    db.refresh(anchor)
    return anchor


def delete_anchor(db: Session, anchor_id: str):
    anchor = get_anchor(db, anchor_id)
    db.delete(anchor)
    db.commit()
    return True
