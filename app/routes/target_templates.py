from __future__ import annotations

from typing import List
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.db import get_db
from app.models.target_template import TargetTemplate
from app.schemas.target_template import (
    TargetTemplateCreate,
    TargetTemplateUpdate,
    TargetTemplateOut,
)

from app.core.security import get_current_admin


router = APIRouter(
    prefix="/api/target-templates",
    tags=["target-templates"],
    dependencies=[Depends(get_current_admin)],
)


@router.get("/", response_model=List[TargetTemplateOut])
def list_templates(db: Session = Depends(get_db)):
    return db.query(TargetTemplate).order_by(TargetTemplate.created_at.desc()).all()


@router.post("/", response_model=TargetTemplateOut, status_code=status.HTTP_201_CREATED)
def create_template(
    payload: TargetTemplateCreate,
    db: Session = Depends(get_db),
):
    tmpl = TargetTemplate(**payload.model_dump())
    db.add(tmpl)
    db.commit()
    db.refresh(tmpl)
    return tmpl


@router.get("/{template_id}", response_model=TargetTemplateOut)
def get_template(template_id: UUID, db: Session = Depends(get_db)):
    tmpl = db.query(TargetTemplate).filter(TargetTemplate.id == template_id).first()
    if not tmpl:
        raise HTTPException(status_code=404, detail="TargetTemplate not found")
    return tmpl


@router.put("/{template_id}", response_model=TargetTemplateOut)
def update_template(
    template_id: UUID,
    payload: TargetTemplateUpdate,
    db: Session = Depends(get_db),
):
    tmpl = db.query(TargetTemplate).filter(TargetTemplate.id == template_id).first()
    if not tmpl:
        raise HTTPException(status_code=404, detail="TargetTemplate not found")

    updates = payload.model_dump(exclude_unset=True)
    for key, value in updates.items():
        setattr(tmpl, key, value)

    db.commit()
    db.refresh(tmpl)
    return tmpl


@router.delete("/{template_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_template(template_id: UUID, db: Session = Depends(get_db)):
    tmpl = db.query(TargetTemplate).filter(TargetTemplate.id == template_id).first()
    if not tmpl:
        raise HTTPException(status_code=404, detail="TargetTemplate not found")

    db.delete(tmpl)
    db.commit()
    return None
