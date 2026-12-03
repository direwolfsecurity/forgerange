# app/routes/range_status.py
#
# GET /api/range/status: is each inventory device answering, and is it
# backed up? Platform admin only, read-only, cached for a minute (see
# app/services/range_status.py). The browser never talks to the devices.

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.policies import assert_platform_admin
from app.core.security import get_current_user
from app.db import get_db
from app.models.range_asset import RangeAsset
from app.schemas.range_asset import RangeStatusOut
from app.services import range_status as status_service

router = APIRouter(prefix="/api/range", tags=["Range"])


def _platform_admin(user=Depends(get_current_user)):
    assert_platform_admin(user)
    return user


@router.get("/status", response_model=RangeStatusOut)
def get_range_status(
    refresh: bool = False,
    db: Session = Depends(get_db),
    _user=Depends(_platform_admin),
):
    assets = [
        {
            "id": str(a.id),
            "name": a.name,
            "status": a.status,
            "mgmt_address": str(a.mgmt_address) if a.mgmt_address else None,
            "oxidized_name": a.oxidized_name,
        }
        for a in db.query(RangeAsset).all()
    ]
    return status_service.range_status(assets, refresh=refresh)
