# app/routes/_event_guards.py
#
# Shared authorization guards for event-scoped routes (event.py, event_teams.py).
# Events are tenant-scoped: org_id set = single-org event; org_id NULL = platform
# event (super_admin-managed, cross-org teams).

from uuid import UUID
from typing import Optional

from app.core.policies import assert_has_capability, assert_platform_admin


def assert_can_read_event(*, user, org_id: Optional[UUID]) -> None:
    """
    event:read. For an org-scoped event the capability helper enforces that the
    caller belongs to that org; for a platform event (org_id None) any event:read
    holder may read.
    """
    assert_has_capability(user=user, capability="event:read", org_id=org_id)


def assert_can_manage_event(*, user, org_id: Optional[UUID], event_id: UUID) -> None:
    """
    event:manage for org events (org-identity enforced by the helper); platform
    events (org_id None) are super_admin-only.

    event_id is passed so resolve_capabilities does not prune event:manage (it
    prunes that capability when no event context is present). For event creation
    the caller pre-generates the event's id and passes it here — event_id is only
    a presence flag in the pruning, never identity-matched.
    """
    if org_id is None:
        assert_platform_admin(user)
    else:
        assert_has_capability(
            user=user,
            capability="event:manage",
            org_id=org_id,
            event_id=event_id,
        )
