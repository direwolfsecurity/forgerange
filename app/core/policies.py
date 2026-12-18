# app/core/policies.py

from uuid import UUID
from fastapi import HTTPException, status

from app.models import User
from app.models.enums import RoleType
from app.core.capabilities import (
    resolve_capabilities,
    resolve_nav_capabilities,
    has_capability,
)


# ============================================================
# Generic capability assertion
# ============================================================

def assert_has_capability(
    *,
    user: User,
    capability: str,
    org_id: UUID | None = None,
    event_id: UUID | None = None,
    experience_id: UUID | None = None,
    team_id: UUID | None = None,
    scope: dict | None = None,
) -> None:
    """
    Assert that a user has a specific capability within an optional scope.

    Supported scope keys (explicit only):
      - org_id
      - event_id
      - experience_id
      - team_id

    event_id and experience_id are distinct scopes (an Experience may or may
    not belong to a parent Event) — experience_id is never folded into
    event_id here.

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

        if "experience_id" in scope and experience_id is None:
            value = scope["experience_id"]
            experience_id = value if isinstance(value, UUID) else UUID(value)

    # ------------------------------------------------------------
    # Resolve effective capabilities
    # ------------------------------------------------------------
    caps = resolve_capabilities(
        user=user,
        org_id=org_id,
        event_id=event_id,
        experience_id=experience_id,
        team_id=team_id,
    )

    if not has_capability(caps, capability):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Insufficient privileges",
        )

    # Tenant-identity enforcement (secure by default): a non-wildcard caller
    # must belong to the org they are acting on. resolve_capabilities only
    # prunes on scope *presence*, never identity, so this is where "belongs to
    # THIS org" is enforced for every assert_can_* that passes an org_id.
    # (event/experience/team identity for resource-by-id routes is resolved and
    # checked at the route via require_same_org — those ids aren't matched here.)
    if org_id is not None and "*" not in caps:
        if getattr(user, "org_id", None) != org_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient privileges",
            )


# ============================================================
# Play
# ============================================================

def assert_can_play(*, user: User, experience, capability: str = "play:access") -> None:
    """
    May this user play (start a session on) this experience?

    play:* is event-scoped: resolve_capabilities prunes it when no event_id is
    given, which refused every non-admin player on an experience with no
    parent event. So:

    - The experience belongs to an event: resolve the capability in that event
      scope (and the experience's org), as before.
    - It has no event: the role's own capability decides, plus tenancy:
        * org-owned: the caller must belong to that org;
        * global (no org): playable only once operational, because a draft
          global experience is somebody's unfinished work.
    super_admin (wildcard) is unrestricted.
    """
    caps = resolve_nav_capabilities(user=user, org_id=getattr(user, "org_id", None))
    wildcard = "*" in caps

    if not wildcard:
        if experience.org_id is None and experience.lifecycle_state != "operational":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient privileges",
            )

    if experience.event_id is not None:
        assert_has_capability(
            user=user,
            capability=capability,
            org_id=experience.org_id,
            event_id=experience.event_id,
            experience_id=experience.id,
        )
        return

    if not has_capability(caps, capability):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Insufficient privileges",
        )

    if (
        not wildcard
        and experience.org_id is not None
        and getattr(user, "org_id", None) != experience.org_id
    ):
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


def assert_can_operate_range(user: User) -> None:
    """
    The range section (health, inventory, map, checker, grey control, Ansible,
    running labs): super admin, or a teacher/admin with range:operate. The
    range is shared, so this is not org-scoped. Setting up servers (Proxmox
    logins, practice servers, building the grey core) stays super-admin only.
    """
    try:
        assert_platform_admin(user)
        return
    except HTTPException:
        pass
    assert_has_capability(user=user, capability="range:operate")


def assert_can_reset_player(*, user: User, target: User) -> None:
    """
    Reset a forgotten password: super admin, anyone with directory:write in
    the same org, or a teacher with players:reset, and then only for a PLAYER
    in the teacher's own org (never a teacher or admin account).
    """
    try:
        assert_platform_admin(user)
        return
    except HTTPException:
        pass
    if target.org_id is None or target.org_id != getattr(user, "org_id", None):
        raise HTTPException(status_code=403, detail="Not enough permissions")
    try:
        assert_can_write_directory(user=user, org_id=target.org_id)
        return
    except HTTPException:
        pass
    assert_has_capability(user=user, capability="players:reset", org_id=target.org_id)
    if target.role != RoleType.player:
        raise HTTPException(status_code=403, detail="Teachers can reset player passwords only")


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
# Content (targets) policies
# ============================================================

def assert_can_read_content(
    *,
    user: User,
    org_id: UUID | None,
) -> None:
    assert_has_capability(
        user=user,
        capability="content:read",
        org_id=org_id,
    )


def assert_can_write_content(
    *,
    user: User,
    org_id: UUID | None,
) -> None:
    assert_has_capability(
        user=user,
        capability="content:write",
        org_id=org_id,
    )


ANCHOR_AWARDED_LOCK_MESSAGE = (
    "This anchor has awards and is immutable. Copy it to make changes."
)


def anchor_has_awards(db, anchor_id) -> bool:
    """True once any award exists against the anchor (someone has played it)."""
    from sqlalchemy import select
    from app.models.anchor_award import AnchorAward

    return (
        db.execute(
            select(AnchorAward.id).where(AnchorAward.anchor_id == anchor_id).limit(1)
        ).first()
        is not None
    )


def assert_anchor_not_awarded(db, anchor_id) -> None:
    """
    Evidence-based lock, independent of the experience lifecycle: an anchor
    with at least one award is frozen — definition, rules and context
    requirements. Edits go to a copy (POST /api/anchors/{id}/copy) so awards
    stay traceable to the exact version that produced them. Migration 006
    enforces the same rule in the database with triggers; this is the API's
    clean 409 in front of it.
    """
    if anchor_has_awards(db, anchor_id):
        raise HTTPException(status_code=409, detail=ANCHOR_AWARDED_LOCK_MESSAGE)


EXPERIENCE_LOCK_MESSAGES = {
    "operational": "Operational experiences are locked for editing.",
    "archived": "Archived experiences are locked for editing.",
}


def assert_experience_not_locked(experience) -> None:
    """
    Server-side lock on authoring writes, so the API itself refuses them
    rather than relying on the frontend hiding the affordance.

    - operational: mirrors app/authoring/policy.py's OPERATIONAL_LOCK — every
      facet (anchors included) is locked once an experience is live.
    - archived: an archived experience is a closed record. To reuse its
      content, copy it; do not edit it in place (decision 2026-11-16).
    """
    message = EXPERIENCE_LOCK_MESSAGES.get(experience.lifecycle_state)
    if message:
        raise HTTPException(status_code=403, detail=message)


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
