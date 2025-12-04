# app/routes/organizations.py

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session, selectinload
from uuid import UUID

from app.db import get_db
from app.core.security import get_current_admin
from app.models import Organization, Team, TeamMember, User
from app.schemas.organizations import OrgCreate, OrgUpdate, OrgOut

router = APIRouter(
    prefix="/api/orgs",
    tags=["Organizations"],
)



def org_with_relationships(db: Session):
    """
    Base query that eager-loads:
      - Organization.teams
      - Team.members
      - TeamMember.user
      - Organization.users

    This matches what OrgOut expects (teams + nested members + users),
    but with an explicit, type-safe loader chain to avoid runtime errors.
    """
    return (
        db.query(Organization)
        .options(
            # Org -> Teams -> TeamMembers -> User
            selectinload(Organization.teams)
                .selectinload(Team.members)
                .selectinload(TeamMember.user),
            # Org -> Users (direct org members)
            selectinload(Organization.users),
        )
    )


# ============================================================
# GET /api/orgs  – list organizations
# ============================================================

@router.get("", response_model=list[OrgOut])
def list_orgs(
    admin=Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    orgs = (
        org_with_relationships(db)
        .order_by(Organization.name.asc())
        .all()
    )
    return orgs


# ============================================================
# POST /api/orgs  – create organization
# ============================================================

@router.post("", response_model=OrgOut, status_code=status.HTTP_201_CREATED)
def create_org(
    data: OrgCreate,
    admin=Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    # Check duplicates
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
    admin=Depends(get_current_admin),
    db: Session = Depends(get_db),
):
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
    admin=Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    org = db.query(Organization).filter(Organization.id == org_id).first()
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")

    # Handle name changes
    if data.name and data.name != org.name:
        if db.query(Organization).filter(Organization.name == data.name).first():
            raise HTTPException(status_code=400, detail="Organization name already exists")
        org.name = data.name

    # Apply updates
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
    admin=Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    org = db.query(Organization).filter(Organization.id == org_id).first()
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")

    db.delete(org)
    db.commit()
    return None
