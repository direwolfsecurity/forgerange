# app/routes/target_templates.py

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

from app.core.security import require_roles
from app.models.enums import RoleType


router = APIRouter(
    prefix="/api/target-templates",
    tags=["target-templates"],
)


# ============================================================
# LIST TEMPLATES (GLOBAL)
# ============================================================
@router.get("/", response_model=List[TargetTemplateOut])
def list_templates(
    db: Session = Depends(get_db),
    _user=Depends(require_roles(RoleType.admin)),
):
    return (
        db.query(TargetTemplate)
        .order_by(TargetTemplate.created_at.desc())
        .all()
    )


# ============================================================
# CREATE TEMPLATE
# ============================================================
@router.post(
    "/",
    response_model=TargetTemplateOut,
    status_code=status.HTTP_201_CREATED,
)
def create_template(
    payload: TargetTemplateCreate,
    db: Session = Depends(get_db),
    _user=Depends(require_roles(RoleType.admin)),
):
    tmpl = TargetTemplate(**payload.model_dump())
    db.add(tmpl)
    db.commit()
    db.refresh(tmpl)
    return tmpl


# ============================================================
# GET TEMPLATE
# ============================================================
@router.get("/{template_id}", response_model=TargetTemplateOut)
def get_template(
    template_id: UUID,
    db: Session = Depends(get_db),
    _user=Depends(require_roles(RoleType.admin)),
):
    tmpl = db.get(TargetTemplate, template_id)
    if not tmpl:
        raise HTTPException(status_code=404, detail="TargetTemplate not found")
    return tmpl


# ============================================================
# UPDATE TEMPLATE
# ============================================================
@router.put("/{template_id}", response_model=TargetTemplateOut)
def update_template(
    template_id: UUID,
    payload: TargetTemplateUpdate,
    db: Session = Depends(get_db),
    _user=Depends(require_roles(RoleType.admin)),
):
    tmpl = db.get(TargetTemplate, template_id)
    if not tmpl:
        raise HTTPException(status_code=404, detail="TargetTemplate not found")

    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(tmpl, key, value)

    db.commit()
    db.refresh(tmpl)
    return tmpl


# ============================================================
# DELETE TEMPLATE
# ============================================================
@router.delete("/{template_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_template(
    template_id: UUID,
    db: Session = Depends(get_db),
    _user=Depends(require_roles(RoleType.admin)),
):
    tmpl = db.get(TargetTemplate, template_id)
    if not tmpl:
        raise HTTPException(status_code=404, detail="TargetTemplate not found")

    db.delete(tmpl)
    db.commit()
    return None
