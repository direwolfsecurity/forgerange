# app/routes/users.py

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from uuid import UUID

from app.db import get_db
from app.core.security import get_current_user, hash_password
from app.models import User, Organization, Team, RoleType, TeamMember
from app.schemas.users import UserCreate, UserOut, UserUpdate, UserPasswordUpdate


router = APIRouter(
    prefix="/api/users",
    tags=["Users"],
)



# ============================================================
# LIST USERS
# ============================================================
@router.get("", response_model=list[UserOut])
def list_users(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    - Admin: sees ALL users
    - Instructor: sees only users in their org
    """

    # --------------------------
    # Admin → get all users
    # --------------------------
    if current_user.role == RoleType.admin:
        users = (
            db.query(User)
            .order_by(User.username.asc())
            .all()
        )

    # --------------------------
    # Instructor → only same org
    # --------------------------
    elif current_user.role == RoleType.instructor:
        users = (
            db.query(User)
            .filter(User.org_id == current_user.org_id)
            .order_by(User.username.asc())
            .all()
        )

    else:
        raise HTTPException(status_code=403, detail="Not enough permissions")

    # --------------------------
    # Attach computed team list
    # --------------------------
    for u in users:
        memberships = (
            db.query(TeamMember)
            .filter(TeamMember.user_id == u.id)
            .all()
        )
        # Create dynamic attribute "teams" on the model instance
        u.teams = [m.team for m in memberships]

    return users


# ============================================================
# CREATE USER
# ============================================================
@router.post("", response_model=UserOut, status_code=status.HTTP_201_CREATED)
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
    if current_user.role == RoleType.admin:
        pass
    elif current_user.role == RoleType.instructor:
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

        # legacy single-role
        role=data.role,

        # NEW: multiple platform roles
        platform_roles=data.platform_roles or ["player"],

        # org assignment
        org_id=data.org_id,

        # NEW avatar fields
        avatar_variant=data.avatar_variant,
        avatar_color=data.avatar_color,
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
    if current_user.role == RoleType.admin:
        memberships = db.query(TeamMember).filter(TeamMember.user_id == user.id).all()
        user.teams = [m.team for m in memberships]
        return user

    if current_user.role == RoleType.instructor:
        if user.org_id != current_user.org_id:
            raise HTTPException(status_code=403, detail="Not enough permissions")
        memberships = db.query(TeamMember).filter(TeamMember.user_id == user.id).all()
        user.teams = [m.team for m in memberships]
        return user

    raise HTTPException(status_code=403, detail="Not enough permissions")


# ============================================================
# UPDATE USER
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
    if current_user.role == RoleType.admin:
        pass
    elif current_user.role == RoleType.instructor:
        if user.org_id != current_user.org_id:
            raise HTTPException(status_code=403, detail="Not enough permissions")
    else:
        raise HTTPException(status_code=403, detail="Not enough permissions")

    # Update safe fields
    if data.username is not None:
        user.username = data.username

    if data.email is not None:
        user.email = data.email

    # legacy single-role
    if data.role is not None:
        user.role = data.role

    # NEW: platform roles list
    if data.platform_roles is not None:
        user.platform_roles = data.platform_roles

    if data.org_id is not None:
        user.org_id = data.org_id

    # NEW avatar fields
    if data.avatar_variant is not None:
        user.avatar_variant = data.avatar_variant

    if data.avatar_color is not None:
        user.avatar_color = data.avatar_color

    db.commit()
    db.refresh(user)
    return user


# ============================================================
# RESET PASSWORD
# ============================================================
@router.put("/{user_id}/password", status_code=status.HTTP_204_NO_CONTENT)
def reset_password(
    user_id: UUID,
    data: UserPasswordUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    user = db.query(User).filter(User.id == user_id).first()

    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    # RBAC
    if current_user.role == RoleType.admin:
        pass
    elif current_user.role == RoleType.instructor:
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
    if current_user.role == RoleType.admin:
        pass
    elif current_user.role == RoleType.instructor:
        if user.org_id != current_user.org_id:
            raise HTTPException(status_code=403, detail="Not enough permissions")
    else:
        raise HTTPException(status_code=403, detail="Not enough permissions")

    db.delete(user)
    db.commit()
    return None
