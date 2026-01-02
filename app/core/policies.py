# app/core/policies.py

from uuid import UUID
from fastapi import HTTPException, status

from app.models import User
from app.core.capabilities import resolve_capabilities, has_capability


# ------------------------------------------------------------
# Generic capability assertion
# ------------------------------------------------------------

def assert_has_capability(
    *,
    user: User,
    capability: str,
    org_id: UUID | None = None,
    event_id: UUID | None = None,
    team_id: UUID | None = None,
) -> None:
    """
    Assert that a user has a specific capability in the given scope.
    Raises HTTP 403 if not permitted.
    """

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


# ------------------------------------------------------------
# Common ForgeRange policies (semantic helpers)
# ------------------------------------------------------------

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
def assert_can_read_directory(*, user: User, org_id: UUID):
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


def assert_can_write_directory(*, user: User, org_id: UUID):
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
# ------------------------------------------------------------
# Teams policies
# ------------------------------------------------------------

def assert_can_read_teams(
    *,
    user: User,
    org_id: UUID,
) -> None:
    """
    Read teams within an organization.
    """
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
    """
    Create/update teams and manage membership.
    """
    assert_has_capability(
        user=user,
        capability="teams:write",
        org_id=org_id,
    )
def assert_org_context_or_platform_admin(user: User) -> None:
    """
    Require org context unless user is platform admin.
    """
    if user.org_id:
        return

    # allow platform admin without org
    assert_platform_admin(user)
