# app/core/capabilities.py

from __future__ import annotations

from typing import Set, Iterable
from uuid import UUID

from app.models import User
from app.models.enums import RoleType


# ------------------------------------------------------------
# Capability vocabulary (strings, intentionally flat)
# ------------------------------------------------------------

Capability = str


# ------------------------------------------------------------
# Role → Capability presets
# ------------------------------------------------------------
# Roles are CONFIGURATION, not logic.
# This is the ONLY place roles are enumerated.
# ------------------------------------------------------------

ROLE_CAPABILITIES: dict[RoleType, set[Capability]] = {
    RoleType.observer: {
        "event:read",
        "analytics:read",
    },

    RoleType.player: {
        "event:read",
        "play:access",
        "play:submit",
        "analytics:read",
    },

    RoleType.instructor: {
        "org:read",
        "org:manage",
        "event:read",
        "event:manage",
        "teams:read",
        "teams:write",
        "content:assign",
        "infra:read",
        "infra:write",
        "analytics:read",
        "experience:write",
        "experience:read",
    },

    RoleType.admin: {
        "org:read",
        "org:manage",
        "event:read",
        "event:manage",
        "teams:read",
        "teams:write",
        "directory:write",
        "content:assign",
        "content:write",
        "infra:read",
        "infra:write",
        "analytics:read",
        "analytics:export",
        "experience:write",
    },

    # Platform-level authority
    RoleType.super_admin: {
        "*",  # wildcard = all capabilities
    },
}


# ------------------------------------------------------------
# Capability Resolution
# ------------------------------------------------------------

def resolve_capabilities(
    *,
    user: User,
    org_id: UUID | None = None,
    event_id: UUID | None = None,
    experience_id: UUID | None = None,
    team_id: UUID | None = None,
    deployment_mode: str = "self_hosted",
) -> Set[Capability]:
    """
    Compute the effective capability set for a user
    given the current scope context.

    event_id and experience_id are distinct scopes: an Event is a multi-party
    container, an Experience is a single lab, and an Experience may or may not
    belong to a parent Event (experiences.event_id is nullable). Callers pass
    a real event_id only when the experience actually has one — do not pass
    an experience's own id as event_id.

    experience_id currently has no contextual-pruning rules of its own (no
    granted capability is experience-scope-gated today); it's accepted here so
    callers have a real parameter to pass instead of aliasing event_id, ahead
    of any future experience-scoped capability work.

    This function is PURE:
    - no DB access
    - no FastAPI dependencies
    - deterministic
    """

    # --------------------------------------------------------
    # Base capabilities from role
    # --------------------------------------------------------

    role_caps = ROLE_CAPABILITIES.get(user.role, set()).copy()

    # Wildcard = full access
    if "*" in role_caps:
        return {"*"}

    caps: Set[Capability] = set(role_caps)

    # --------------------------------------------------------
    # Contextual pruning (prevents dead UI / invalid access)
    # --------------------------------------------------------

    # No org context → remove org-bound powers
    if not org_id:
        caps.discard("org:read")
        caps.discard("org:manage")
        caps.discard("directory:write")
        caps.discard("infra:read")
        caps.discard("infra:write")
        caps.discard("analytics:export")

    # No event context → remove event-bound powers
    if not event_id:
        caps.discard("event:manage")
        caps.discard("content:assign")
        caps.discard("play:access")
        caps.discard("play:submit")

    # Deployment-mode constraints (future-safe)
    if deployment_mode == "saas":
        caps.discard("platform:admin")

    return caps


# ------------------------------------------------------------
# Capability helpers (used by policies)
# ------------------------------------------------------------

def has_capability(
    caps: Iterable[Capability],
    required: Capability,
) -> bool:
    if "*" in caps:
        return True
    return required in caps
