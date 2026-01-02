# app/routes/organizations.py

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session, selectinload
from uuid import UUID

from app.db import get_db
from app.core.security import get_current_user
from app.core.policies import (
    assert_can_manage_org,
    assert_platform_admin,
)
from app.models import Organization, Team, TeamMember, User
from app.schemas.organizations import OrgCreate, OrgUpdate, OrgOut


router = APIRouter(
    prefix="/api/orgs",
    tags=["Organizations"],
)


# ------------------------------------------------------------
# Query helper
# ------------------------------------------------------------

def org_with_relationships(db: Session):
    return (
        db.query(Organization)
        .options(
            selectinload(Organization.teams)
                .selectinload(Team.members)
                .selectinload(TeamMember.user),
            selectinload(Organization.users),
        )
    )


# ============================================================
# GET /api/orgs — list organizations
# ============================================================

@router.get("", response_model=list[OrgOut])
def list_orgs(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    # Platform admin sees all orgs
    try:
        assert_platform_admin(user)
        return (
            org_with_relationships(db)
            .order_by(Organization.name.asc())
            .all()
        )
    except HTTPException:
        pass

    # Org-scoped admin sees their org only
    if not user.org_id:
        raise HTTPException(
            status_code=403,
            detail="Organization context required",
        )

    assert_can_manage_org(user=user, org_id=user.org_id)

    return (
        org_with_relationships(db)
        .filter(Organization.id == user.org_id)
        .order_by(Organization.name.asc())
        .all()
    )


# ============================================================
# POST /api/orgs — create organization (platform only)
# ============================================================

@router.post("", response_model=OrgOut, status_code=status.HTTP_201_CREATED)
def create_org(
    data: OrgCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    assert_platform_admin(user)

    if db.query(Organization).filter(Organization.name == data.name).first():
        raise HTTPException(status_code=400, detail="Organization name already exists")

    org = Organization(
        name=data.name,
        description=data.description,
    )

    db.add(org)
    db.commit()
    db.refresh(org)
    return org


# ============================================================
# GET /api/orgs/{org_id}
# ============================================================

@router.get("/{org_id}", response_model=OrgOut)
def get_org(
    org_id: UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    # Platform admin allowed
    try:
        assert_platform_admin(user)
    except HTTPException:
        assert_can_manage_org(user=user, org_id=org_id)

    org = (
        org_with_relationships(db)
        .filter(Organization.id == org_id)
        .first()
    )

    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")

    return org


# ============================================================
# PUT /api/orgs/{org_id}
# ============================================================

@router.put("/{org_id}", response_model=OrgOut)
def update_org(
    org_id: UUID,
    data: OrgUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        assert_platform_admin(user)
    except HTTPException:
        assert_can_manage_org(user=user, org_id=org_id)

    org = db.query(Organization).filter(Organization.id == org_id).first()
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")

    if data.name and data.name != org.name:
        if db.query(Organization).filter(Organization.name == data.name).first():
            raise HTTPException(status_code=400, detail="Organization name already exists")
        org.name = data.name

    if data.description is not None:
        org.description = data.description

    db.commit()
    db.refresh(org)
    return org


# ============================================================
# DELETE /api/orgs/{org_id}
# ============================================================

@router.delete("/{org_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_org(
    org_id: UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    assert_platform_admin(user)

    org = db.query(Organization).filter(Organization.id == org_id).first()
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")

    db.delete(org)
    db.commit()
    return None
