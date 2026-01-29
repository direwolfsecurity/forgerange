# app/core/policies.py

from uuid import UUID
from fastapi import HTTPException, status

from app.models import User
from app.core.capabilities import resolve_capabilities, has_capability


# ============================================================
# Generic capability assertion
# ============================================================

def assert_has_capability(
    *,
    user: User,
    capability: str,
    org_id: UUID | None = None,
    event_id: UUID | None = None,
    team_id: UUID | None = None,
    scope: dict | None = None,
) -> None:
    """
    Assert that a user has a specific capability within an optional scope.

    Supported scope keys (explicit only):
      - org_id
      - event_id
      - team_id
      - experience_id (alias for event_id)

    Raises HTTP 403 if not permitted.
    """

    # ------------------------------------------------------------
    # Normalize scope → explicit parameters (NO implicit overrides)
    # ------------------------------------------------------------
    if scope:
        if not isinstance(scope, dict):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid scope format",
            )

        if "org_id" in scope and org_id is None:
            org_id = UUID(scope["org_id"])

        if "team_id" in scope and team_id is None:
            team_id = UUID(scope["team_id"])

        if "event_id" in scope and event_id is None:
            event_id = UUID(scope["event_id"])

        # Experience lifecycle is event-scoped
        if "experience_id" in scope and event_id is None:
            value = scope["experience_id"]
            event_id = value if isinstance(value, UUID) else UUID(value)

    # ------------------------------------------------------------
    # Resolve effective capabilities
    # ------------------------------------------------------------
    caps = resolve_capabilities(
        user=user,
        org_id=org_id,
        event_id=event_id,
        team_id=team_id,
    )

    if not has_capability(caps, capability):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Insufficient privileges",
        )


# ============================================================
# Organization policies
# ============================================================

def assert_can_manage_org(
    *,
    user: User,
    org_id: UUID | None,
) -> None:
    assert_has_capability(
        user=user,
        capability="org:manage",
        org_id=org_id,
    )


def assert_can_read_org(
    *,
    user: User,
    org_id: UUID | None,
) -> None:
    assert_has_capability(
        user=user,
        capability="org:read",
        org_id=org_id,
    )


def assert_platform_admin(user: User) -> None:
    """
    Platform-wide authority (super admin).
    """
    assert_has_capability(
        user=user,
        capability="platform:admin",
    )


# ============================================================
# Directory policies
# ============================================================

def assert_can_read_directory(*, user: User, org_id: UUID) -> None:
    try:
        assert_platform_admin(user)
        return
    except HTTPException:
        pass

    assert_has_capability(
        user=user,
        capability="directory:read",
        org_id=org_id,
    )


def assert_can_write_directory(*, user: User, org_id: UUID) -> None:
    try:
        assert_platform_admin(user)
        return
    except HTTPException:
        pass

    assert_has_capability(
        user=user,
        capability="directory:write",
        org_id=org_id,
    )


# ============================================================
# Team policies
# ============================================================

def assert_can_read_teams(
    *,
    user: User,
    org_id: UUID,
) -> None:
    assert_has_capability(
        user=user,
        capability="teams:read",
        org_id=org_id,
    )


def assert_can_write_teams(
    *,
    user: User,
    org_id: UUID,
) -> None:
    assert_has_capability(
        user=user,
        capability="teams:write",
        org_id=org_id,
    )


# ============================================================
# Context enforcement helpers
# ============================================================

def assert_org_context_or_platform_admin(user: User) -> None:
    """
    Require org context unless user is platform admin.
    """
    if user.org_id:
        return

    assert_platform_admin(user)

# ============================================================
# Experience policies
# ============================================================

def assert_can_write_experience(
    *,
    user: User,
    experience_id: UUID,
) -> None:
    assert_has_capability(
        user=user,
        capability="experience:write",
        scope={"experience_id": experience_id},
    )
