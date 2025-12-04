# app/routes/anchors.py

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Anchor, Target
from app.schemas.anchor import AnchorOut, AnchorCreate, AnchorUpdate
from app.core.security import get_current_user, get_current_admin

router = APIRouter(
    prefix="/api/anchors",
    tags=["Anchors"],
)



# ---------------------------------------------------------
# LIST ANCHORS
# ---------------------------------------------------------
@router.get("", response_model=list[AnchorOut], dependencies=[Depends(get_current_admin)])
def list_anchors(
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db),
):
    anchors = (
        db.query(Anchor)
        .order_by(Anchor.created_at.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )
    return anchors


# ---------------------------------------------------------
# GET SINGLE ANCHOR
# ---------------------------------------------------------
@router.get("/{anchor_id}", response_model=AnchorOut)
def get_anchor(
    anchor_id: str,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    anchor = db.query(Anchor).filter(Anchor.id == anchor_id).first()
    if not anchor:
        raise HTTPException(status_code=404, detail="Anchor not found")
    return anchor


# ---------------------------------------------------------
# CREATE ANCHOR
# ---------------------------------------------------------
@router.post("", response_model=AnchorOut, status_code=201, dependencies=[Depends(get_current_admin)])
def create_anchor(
    data: AnchorCreate,
    db: Session = Depends(get_db),
):
    # Validate target exists (anchors must belong to a target)
    if data.target_id:
        target = db.query(Target).filter(Target.id == data.target_id).first()
        if not target:
            raise HTTPException(status_code=400, detail="Target not found")

    anchor = Anchor(
        target_id=data.target_id,
        name=data.name,
        description=data.description,
        points=data.points,
        cvss_weight=data.cvss_weight,
        mitre_technique_id=data.mitre_technique_id,
        mitre_tactic_id=data.mitre_tactic_id,
    )

    db.add(anchor)
    db.commit()
    db.refresh(anchor)
    return anchor


# ---------------------------------------------------------
# UPDATE ANCHOR
# ---------------------------------------------------------
@router.put("/{anchor_id}", response_model=AnchorOut, dependencies=[Depends(get_current_admin)])
def update_anchor(
    anchor_id: str,
    data: AnchorUpdate,
    db: Session = Depends(get_db),
):
    anchor = db.query(Anchor).filter(Anchor.id == anchor_id).first()
    if not anchor:
        raise HTTPException(status_code=404, detail="Anchor not found")

    # PATCH-style update
    update_data = data.dict(exclude_unset=True)
    for key, value in update_data.items():
        setattr(anchor, key, value)

    db.commit()
    db.refresh(anchor)
    return anchor


# ---------------------------------------------------------
# DELETE ANCHOR
# ---------------------------------------------------------
@router.delete("/{anchor_id}", dependencies=[Depends(get_current_admin)])
def delete_anchor(
    anchor_id: str,
    db: Session = Depends(get_db),
):
    anchor = db.query(Anchor).filter(Anchor.id == anchor_id).first()
    if not anchor:
        raise HTTPException(status_code=404, detail="Anchor not found")

    db.delete(anchor)
    db.commit()
    return {"detail": "Deleted"}
