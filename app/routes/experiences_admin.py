from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.db import get_db
from app.core.security import require_roles
from app.models.experience import Experience
from app.models.enums import RoleType
from app.schemas.experience import ExperienceCreateAdmin, ExperienceOut

router = APIRouter(
    prefix="/api/admin/experiences",
    tags=["Admin"],
)

@router.post(
    "",
    response_model=ExperienceOut,
    status_code=status.HTTP_201_CREATED,
)
def create_experience_admin(
    payload: ExperienceCreateAdmin,
    db: Session = Depends(get_db),
    _user=Depends(require_roles(RoleType.admin)),  # global admin only
):
    exp = Experience(
        name=payload.name,
        description=payload.description,
        mode=payload.mode,
        start_time=payload.start_time,
        end_time=payload.end_time,
        org_id=payload.org_id,
    )
    db.add(exp)
    db.commit()
    db.refresh(exp)
    return exp
