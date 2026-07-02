# app/routes/read/frameworks.py

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.db import get_db
from app.core.security import require_roles
from app.models.enums import RoleType
from app.models.framework import Framework


router = APIRouter(
    prefix="/api/read",
    tags=["Read"],
)


@router.get("/frameworks")
def list_frameworks(
    db: Session = Depends(get_db),
    q: Optional[str] = Query(
        None,
        description="Optional search over framework name/key (case-insensitive substring match).",
    ),
    type: Optional[str] = Query(
        None,
        description="Optional framework type filter (e.g., mitre, pps, research, fictional, custom).",
    ),
    _user=Depends(require_roles(RoleType.admin, RoleType.instructor)),
):
    """
    Read-only framework catalog.

    Purpose:
      - populate frontend dropdowns for binding frameworks to experiences
      - no mutation, no lifecycle logic

    Returns a minimal, stable shape derived directly from the frameworks table.
    """
    # AuthN/AuthZ: match existing experience authoring access model (admin/instructor).
    # (If you later convert this to capability-based read gating, do it consistently across read routes.)
    query = db.query(Framework)

    if type:
        query = query.filter(Framework.type == type)

    if q:
        like = f"%{q.strip()}%"
        query = query.filter((Framework.name.ilike(like)) | (Framework.key.ilike(like)))

    frameworks = query.order_by(Framework.name.asc()).all()

    # Return dicts (no new schemas). Frontend can rely on these keys.
    return [
        {
            "id": str(f.id),
            "key": f.key,
            "name": f.name,
            "type": f.type,
            "version": f.version,
            "source_uri": f.source_uri,
            "description": f.description,
            "metadata_json": f.metadata_json,
            "created_at": f.created_at.isoformat() if f.created_at else None,
        }
        for f in frameworks
    ]
