from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from uuid import UUID

from app.db import get_db
from app.core.security import get_current_user, hash_password
from app.models.base_models import User, Organization, Team, RoleType
from app.schemas.users import UserCreate, UserOut, UserUpdate, UserPasswordUpdate

router = APIRouter(tags=["Users"])


# ============================================================
# LIST USERS
# ============================================================
@router.get("/", response_model=list[UserOut])
def list_users(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    - Admin: sees ALL users
    - Instructor: sees only users in their org
    - Others: forbidden
    """
    if current_user.role is RoleType.admin:
        return db.query(User).order_by(User.username.asc()).all()

    if current_user.role is RoleType.instructor:
        return (
            db.query(User)
            .filter(User.org_id == current_user.org_id)
            .order_by(User.username.asc())
            .all()
        )

    raise HTTPException(status_code=403, detail="Not enough permissions")


# ============================================================
# CREATE USER
# ============================================================
@router.post("/", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def create_user(
    data: UserCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Admin: create users in ANY org
    Instructor: create users ONLY inside their org
    Players/observers: forbidden
    """
    # Role enforcement
    if current_user.role is RoleType.admin:
        pass
    elif current_user.role is RoleType.instructor:
        if data.org_id != current_user.org_id:
            raise HTTPException(status_code=403, detail="Not enough permissions")
    else:
        raise HTTPException(status_code=403, detail="Not enough permissions")

    # Validate organization
    org = None
    if data.org_id:
        org = (
            db.query(Organization)
            .filter(Organization.id == data.org_id)
            .first()
        )
        if not org:
            raise HTTPException(status_code=400, detail="Invalid organization ID")

    # Validate team
    if data.team_id:
        team = db.query(Team).filter(Team.id == data.team_id).first()
        if not team:
            raise HTTPException(status_code=400, detail="Invalid team ID")

        if org and team.org_id != org.id:
            raise HTTPException(
                status_code=400,
                detail="Team does not belong to the specified organization",
            )

    # Duplicate username/email checks
    if db.query(User).filter(User.username == data.username).first():
        raise HTTPException(status_code=400, detail="Username already exists")

    if data.email and db.query(User).filter(User.email == data.email).first():
        raise HTTPException(status_code=400, detail="Email already exists")

    # Create user
    new_user = User(
        username=data.username,
        email=data.email,
        password_hash=hash_password(data.password),
        role=data.role,
        org_id=data.org_id,
        team_id=data.team_id,
    )

    db.add(new_user)
    db.commit()
    db.refresh(new_user)
    return new_user


# ============================================================
# GET USER
# ============================================================
@router.get("/{user_id}", response_model=UserOut)
def get_user(
    user_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    # RBAC
    if current_user.role is RoleType.admin:
        return user

    if current_user.role is RoleType.instructor:
        if user.org_id != current_user.org_id:
            raise HTTPException(status_code=403, detail="Not enough permissions")
        return user

    raise HTTPException(status_code=403, detail="Not enough permissions")


# ============================================================
# UPDATE USER (non-password fields only)
# ============================================================
@router.put("/{user_id}", response_model=UserOut)
def update_user(
    user_id: UUID,
    data: UserUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    # RBAC
    if current_user.role is RoleType.admin:
        pass
    elif current_user.role is RoleType.instructor:
        if user.org_id != current_user.org_id:
            raise HTTPException(status_code=403, detail="Not enough permissions")
    else:
        raise HTTPException(status_code=403, detail="Not enough permissions")

    # Update safe fields
    if data.email is not None:
        user.email = data.email

    if data.role is not None:
        user.role = data.role

    if data.org_id is not None:
        user.org_id = data.org_id

    if data.team_id is not None:
        user.team_id = data.team_id

    db.commit()
    db.refresh(user)
    return user


# ============================================================
# RESET PASSWORD (dedicated endpoint)
# ============================================================
@router.put("/{user_id}/password", status_code=status.HTTP_204_NO_CONTENT)
def reset_password(
    user_id: UUID,
    data: UserPasswordUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Admin: can reset any password
    Instructor: can reset only inside their org
    Players/observers: forbidden
    """
    user = db.query(User).filter(User.id == user_id).first()

    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    # RBAC
    if current_user.role is RoleType.admin:
        pass
    elif current_user.role is RoleType.instructor:
        if user.org_id != current_user.org_id:
            raise HTTPException(status_code=403, detail="Not enough permissions")
    else:
        raise HTTPException(status_code=403, detail="Not enough permissions")

    user.password_hash = hash_password(data.password)

    db.commit()
    return None


# ============================================================
# DELETE USER
# ============================================================
@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_user(
    user_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    user = db.query(User).filter(User.id == user_id).first()

    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    # RBAC
    if current_user.role is RoleType.admin:
        pass
    elif current_user.role is RoleType.instructor:
        if user.org_id != current_user.org_id:
            raise HTTPException(status_code=403, detail="Not enough permissions")
    else:
        raise HTTPException(status_code=403, detail="Not enough permissions")

    db.delete(user)
    db.commit()

    return None
