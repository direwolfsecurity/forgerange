# app/routes/getting_started.py
#
# Home, for a teacher whose ForgeRange is new: which of the first steps are
# done. Only counts, for the teacher's own school (a platform admin: all).

from fastapi import APIRouter, Depends
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.policies import assert_has_capability
from app.core.security import get_current_user
from app.db import get_db
from app.models import ProxmoxNode, Team, User
from app.models.enums import RoleType
from app.models.range_asset import RangeAsset
from app.models.school_class import SchoolClass
from app.models.team_asset import TeamAsset
from app.services.team_equipment import is_platform_admin

router = APIRouter(tags=["Home"])


@router.get("/api/getting-started")
def getting_started(db: Session = Depends(get_db), user=Depends(get_current_user)):
    org_id = getattr(user, "org_id", None)
    assert_has_capability(user=user, capability="teams:read", org_id=org_id)
    everyone = is_platform_admin(user)

    def own(query, column):
        return query if everyone else query.filter(column == org_id)

    with_server = (db.query(Team.id).join(TeamAsset, TeamAsset.team_id == Team.id)
                   .join(RangeAsset, RangeAsset.id == TeamAsset.asset_id)
                   .filter(RangeAsset.kind == "hypervisor", RangeAsset.status != "retired").distinct())
    servers = (db.query(ProxmoxNode.id).count()
               or db.query(RangeAsset.id).outerjoin(TeamAsset, TeamAsset.asset_id == RangeAsset.id)
               .filter(RangeAsset.kind == "hypervisor", RangeAsset.status != "retired",
                       or_(TeamAsset.team_id.isnot(None), RangeAsset.zone == "seat")).count())
    return {
        "has_server": bool(servers),
        "can_add_server": everyone,
        "classes": own(db.query(SchoolClass.id), SchoolClass.org_id).count(),
        "players": own(db.query(User.id).filter(User.role == RoleType.player), User.org_id).count(),
        "teams": own(db.query(Team.id), Team.org_id).count(),
        "teams_with_server": own(with_server, Team.org_id).count(),
    }
