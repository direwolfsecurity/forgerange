# app/routes/read/dimensions.py

from uuid import UUID
from typing import List

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db import get_db
from app.core.security import require_roles, require_same_org
from app.models.enums import RoleType
from app.models.dimension import Dimension
from app.models.experience import Experience
from app.models.experience_dimension import ExperienceDimension
from app.schemas.dimensions import (
    DimensionOut,
    ExperienceDimensionsResponse,
)

router = APIRouter(
    prefix="/api/read",
    tags=["Dimensions (Read)"],
)

# ---------------------------------------------------------------------
# List ALL dimensions (global inventory)
# ---------------------------------------------------------------------

@router.get(
    "/dimensions",
    response_model=List[DimensionOut],
)
def list_dimensions(db: Session = Depends(get_db)):
    dims = db.query(Dimension).order_by(Dimension.key).all()

    return [
        DimensionOut(
            key=d.key,
            name=d.name,
            description=d.description,
            metadata_json=d.metadata_json,
        )
        for d in dims
    ]


# ---------------------------------------------------------------------
# List dimensions declared by a specific experience
# ---------------------------------------------------------------------

@router.get(
    "/experiences/{experience_id}/dimensions",
    response_model=ExperienceDimensionsResponse,
)
def get_experience_dimensions(
    experience_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles(RoleType.admin, RoleType.instructor)),
):
    experience = db.get(Experience, experience_id)
    if experience is None:
        raise HTTPException(status_code=404, detail="Experience not found")
    require_same_org(experience.org_id, current_user)

    dims = (
        db.query(Dimension)
        .join(
            ExperienceDimension,
            ExperienceDimension.dimension_key == Dimension.key,
        )
        .filter(ExperienceDimension.experience_id == experience_id)
        .order_by(Dimension.key)
        .all()
    )

    return {
        "experience_id": experience_id,
        "dimensions": [
            DimensionOut(
                key=d.key,
                name=d.name,
                description=d.description,
                metadata_json=d.metadata_json,
            )
            for d in dims
        ],
    }
