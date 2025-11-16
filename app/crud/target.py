from sqlalchemy.orm import Session
from fastapi import HTTPException
from app.models.base_models import Target
from app.schemas.target import TargetCreate, TargetUpdate

def get_target(db: Session, target_id: str):
    target = db.query(Target).filter(Target.id == target_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="Target not found")
    return target

def get_targets(db: Session, skip: int = 0, limit: int = 100):
    return db.query(Target).order_by(Target.created_at.desc()).offset(skip).limit(limit).all()

def create_target(db: Session, data: TargetCreate):
    db_target = Target(
        hostname=data.hostname,
        ip_address=str(data.ip_address) if data.ip_address else None,
        os=data.os,
        cvss=data.cvss,
        cve=data.cve,
        services=data.services,
        difficulty_level=data.difficulty_level,
        event_id=data.event_id,
        mitre_tactic_id=data.mitre_tactic_id,
        mitre_technique_id=data.mitre_technique_id,
    )
    db.add(db_target)
    db.commit()
    db.refresh(db_target)
    return db_target

def update_target(db: Session, target_id: str, data: TargetUpdate):
    target = get_target(db, target_id)

    update_data = data.model_dump(exclude_unset=True)
    if "ip_address" in update_data and update_data["ip_address"] is not None:
        update_data["ip_address"] = str(update_data["ip_address"])

    for field, value in update_data.items():
        setattr(target, field, value)

    db.commit()
    db.refresh(target)
    return target

def delete_target(db: Session, target_id: str):
    target = get_target(db, target_id)
    db.delete(target)
    db.commit()
    return True
