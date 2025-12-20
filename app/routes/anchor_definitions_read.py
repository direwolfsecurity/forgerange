from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sqlalchemy import select

from app.db import get_db
from app.core.security import get_current_admin
from app.models.anchor_definition import AnchorDefinition
from app.schemas.anchor_definition import AnchorDefinitionOut


router = APIRouter(
    prefix="/api/anchor-definitions",
    tags=["Anchor Definitions"],
)


@router.get(
    "/anchors/{anchor_id}",
    response_model=AnchorDefinitionOut | None,
)
def get_definition_for_anchor(
    anchor_id: UUID,
    db: Session = Depends(get_db),
    _user=Depends(get_current_admin),
):
    row = db.execute(
        select(AnchorDefinition)
        .where(AnchorDefinition.anchor_id == anchor_id)
    ).scalar_one_or_none()

    if not row:
        return None

    return AnchorDefinitionOut.model_validate(row, from_attributes=True)
