# app/routes/users.py  (validated version)

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from uuid import UUID

from app.db import get_db
from app.core.security import hash_password, get_current_admin
from app.models.base_models import User, Team, Organization
from app.schemas.users import UserCreate, UserUpdate, UserOut

router = APIRouter(tags=["Users"])


# ============================================================
# LIST USERS
# ============================================================

@router.get("/", response_model=list[UserOut])
def list_users(admin=Depends(get_current_admin), db: Session = Depends(get_db)):
    return db.query(User).order_by(User.username.asc()).all()


# ============================================================
# CREATE USER (with org/team validation)
# ============================================================

@router.post("/", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def create_user(
    data: UserCreate,
    admin=Depends(get_current_admin),
    db: Session = Depends(get_db)
):
    # 1. Required org_id must exist
    org = db.query(Organization).filter(Organization.id == data.org_id).first()
    if not org:
        raise HTTPException(status_code=400, detail="Organization not found")

    # 2. Optional team must belong to same org
    team = None
    if data.team_id:
        team = db.query(Team).filter(Team.id == data.team_id).first()
        if not team:
            raise HTTPException(status_code=400, detail="Team not found")
        if team.org_id != data.org_id:
            raise HTTPException(
                status_code=400,
                detail="Team does not belong to selected organization"
            )

    # 3. Duplicate username protection
    if db.query(User).filter(User.username == data.username).first():
        raise HTTPException(status_code=400, detail="Username already exists")

    # 4. Create user
    user = User(
        username=data.username,
        email=data.email,
        password_hash=hash_password(data.password),
        role=data.role,
        org_id=data.org_id,
        team_id=data.team_id
    )

    db.add(user)
    db.commit()
    db.refresh(user)
    return user


# ============================================================
# GET USER
# ============================================================

@router.get("/{user_id}", response_model=UserOut)
def get_user(user_id: UUID, admin=Depends(get_current_admin), db: Session = Depends(get_db)):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return user


# ============================================================
# UPDATE USER (with validation)
# ============================================================

@router.put("/{user_id}", response_model=UserOut)
def update_user(
    user_id: UUID,
    data: UserUpdate,
    admin=Depends(get_current_admin),
    db: Session = Depends(get_db)
):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    # 1. Validate org_id
    org = db.query(Organization).filter(Organization.id == data.org_id).first()
    if not org:
        raise HTTPException(status_code=400, detail="Organization not found")

    # 2. Validate team belongs to same org
    if data.team_id:
        team = db.query(Team).filter(Team.id == data.team_id).first()
        if not team:
            raise HTTPException(status_code=400, detail="Team not found")
        if team.org_id != data.org_id:
            raise HTTPException(
                status_code=400,
                detail="Team does not belong to selected organization"
            )

    # Apply updates
    user.username = data.username
    user.email = data.email
    user.role = data.role
    user.org_id = data.org_id
    user.team_id = data.team_id

    db.commit()
    db.refresh(user)
    return user


# ============================================================
# DELETE USER
# ============================================================

@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_user(user_id: UUID, admin=Depends(get_current_admin), db: Session = Depends(get_db)):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    db.delete(user)
    db.commit()
    return None
