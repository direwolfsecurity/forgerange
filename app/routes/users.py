from __future__ import annotations

from uuid import UUID
from typing import Dict, List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session, joinedload

from app.db import get_db
from app.core.orgs import single_org_id
from app.core.security import get_current_user, hash_password
from app.core.policies import (
    assert_platform_admin,
    assert_can_reset_player,
    assert_can_read_directory,
    assert_can_write_directory,
    assert_org_context_or_platform_admin,
)
from app.models import User, Organization, RoleType, TeamMember
from app.services import economy
from app.schemas.users import (
    UserCreate,
    UserOut,
    UserUpdate,
    UserPasswordUpdate,
)

router = APIRouter(
    prefix="/api/users",
    tags=["Users"],
)


# ------------------------------------------------------------
# Helper: attach teams
# ------------------------------------------------------------

def _attach_teams(db: Session, users: list[User]) -> None:
    if not users:
        return

    user_ids = [u.id for u in users]

    memberships = (
        db.query(TeamMember)
        .options(joinedload(TeamMember.team))
        .filter(TeamMember.user_id.in_(user_ids))
        .all()
    )

    teams_by_user: Dict[UUID, List] = {}
    for m in memberships:
        teams_by_user.setdefault(m.user_id, []).append(m.team)

    for u in users:
        u.teams = teams_by_user.get(u.id, [])


# ============================================================
# GET /api/users — list users
# ============================================================

@router.get("", response_model=list[UserOut])
def list_users(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    # Allow org-scoped users OR platform admin
    assert_org_context_or_platform_admin(user)

    # Platform admin sees all users
    try:
        assert_platform_admin(user)
        users = db.query(User).order_by(User.username.asc()).all()
    except HTTPException:
        # Org-scoped directory read
        assert_can_read_directory(user=user, org_id=user.org_id)

        users = (
            db.query(User)
            .filter(User.org_id == user.org_id)
            .order_by(User.username.asc())
            .all()
        )

    _attach_teams(db, users)
    return users



# ============================================================
# POST /api/users — create user
# ============================================================

@router.post("", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def create_user(
    data: UserCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    assert_org_context_or_platform_admin(user)

    try:
        # Platform admin: must specify org
        assert_platform_admin(user)
        target_org_id = data.org_id or single_org_id()
        if not target_org_id:
            raise HTTPException(
                status_code=400,
                detail="Organization is required for platform admin",
            )
    except HTTPException:
        # Org-scoped directory write
        assert_can_write_directory(user=user, org_id=user.org_id)

        if data.org_id and data.org_id != user.org_id:
            raise HTTPException(status_code=403, detail="Not enough permissions")

        if data.role == RoleType.admin:
            raise HTTPException(status_code=403, detail="Not enough permissions")

        target_org_id = user.org_id


    # Validate organization
    if target_org_id:
        org = (
            db.query(Organization)
            .filter(Organization.id == target_org_id)
            .first()
        )
        if not org:
            raise HTTPException(status_code=400, detail="Invalid organization ID")

    # Uniqueness checks
    if db.query(User).filter(User.username == data.username).first():
        raise HTTPException(status_code=400, detail="Username already exists")

    if data.email and db.query(User).filter(User.email == data.email).first():
        raise HTTPException(status_code=400, detail="Email already exists")

    new_user = User(
        username=data.username,
        email=data.email,
        password_hash=hash_password(data.password),
        role=data.role,
        platform_roles=data.platform_roles or ["player"],
        org_id=target_org_id,
        avatar_variant=data.avatar_variant,
        avatar_color=data.avatar_color,
    )

    db.add(new_user)
    db.commit()
    db.refresh(new_user)
    economy.sync_soon(db, new_user.org_id, getattr(user, "username", None) or "forgerange")
    return new_user


# ============================================================
# GET /api/users/{user_id}
# ============================================================

@router.get("/{user_id}", response_model=UserOut)
def get_user(
    user_id: UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    assert_org_context_or_platform_admin(user)

    target = db.query(User).filter(User.id == user_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="User not found")

    # Platform admin OR org-scoped read
    try:
        assert_platform_admin(user)
    except HTTPException:
        if target.org_id != user.org_id:
            raise HTTPException(status_code=403, detail="Not enough permissions")

        assert_can_read_directory(user=user, org_id=user.org_id)

    _attach_teams(db, [target])
    return target


# ============================================================
# PUT /api/users/{user_id}
# ============================================================

@router.put("/{user_id}", response_model=UserOut)
def update_user(
    user_id: UUID,
    data: UserUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    assert_org_context_or_platform_admin(user)

    target = db.query(User).filter(User.id == user_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="User not found")

    try:
        assert_platform_admin(user)
    except HTTPException:
        if target.org_id != user.org_id:
            raise HTTPException(status_code=403, detail="Not enough permissions")

        assert_can_write_directory(user=user, org_id=user.org_id)

        if data.org_id is not None and data.org_id != user.org_id:
            raise HTTPException(status_code=403, detail="Not enough permissions")

        if data.role == RoleType.admin:
            raise HTTPException(status_code=403, detail="Not enough permissions")

    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(target, field, value)

    db.commit()
    db.refresh(target)
    economy.sync_soon(db, target.org_id, getattr(user, "username", None) or "forgerange")
    return target


# ============================================================
# PUT /api/users/{user_id}/password
# ============================================================

@router.put("/{user_id}/password", status_code=status.HTTP_204_NO_CONTENT)
def reset_password(
    user_id: UUID,
    data: UserPasswordUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    assert_org_context_or_platform_admin(user)

    target = db.query(User).filter(User.id == user_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="User not found")

    assert_can_reset_player(user=user, target=target)
    if target.role in (RoleType.admin, RoleType.super_admin):
        assert_platform_admin(user)

    target.password_hash = hash_password(data.password)
    # The teacher chose this one, so the player can log in with it as it is.
    target.must_change_password = False
    db.commit()
    return None


# ============================================================
# DELETE /api/users/{user_id}
# ============================================================

@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_user(
    user_id: UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    target = db.query(User).filter(User.id == user_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="User not found")

    try:
        assert_platform_admin(user)
    except HTTPException:
        if target.org_id != user.org_id:
            raise HTTPException(status_code=403, detail="Not enough permissions")

        assert_can_write_directory(user=user, org_id=user.org_id)

        if target.role == RoleType.admin:
            raise HTTPException(status_code=403, detail="Not enough permissions")

    org_id = target.org_id
    db.delete(target)
    db.commit()
    economy.sync_soon(db, org_id, getattr(user, "username", None) or "forgerange")
    return None
