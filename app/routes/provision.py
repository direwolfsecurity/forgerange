# app/routes/provision.py

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.db import get_db
from app.core.security import get_current_admin
from app.models.target_instance import TargetInstance
from app.schemas.target_instance import TargetInstanceOut
from app.orchestrator.provisioner import provision_target_instance

router = APIRouter(
    prefix="/api/provision",
    tags=["provision"],
    dependencies=[Depends(get_current_admin)],
)


@router.post(
    "/instances/{instance_id}",
    response_model=TargetInstanceOut,
    status_code=status.HTTP_200_OK,
)
def provision_instance_endpoint(
    instance_id: UUID,
    db: Session = Depends(get_db),
):
    inst = (
        db.query(TargetInstance)
        .filter(TargetInstance.id == instance_id)
        .first()
    )
    if not inst:
        raise HTTPException(status_code=404, detail="TargetInstance not found")

    if inst.state not in ("pending", "error"):
        raise HTTPException(
            status_code=400,
            detail=f"TargetInstance is in state={inst.state}, cannot provision",
        )

    inst = provision_target_instance(db, inst)
    return inst
