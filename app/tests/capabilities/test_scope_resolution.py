#/app/tests/capabilities/test_scope_resolution.py
#
# Golden coverage for the event_id/experience_id scope fix (Tier 3,
# docs/cleanup_and_db_adoption_brief.md). Before the fix, both
# resolve_capabilities call sites treated an experience's own id as event_id
# ("experience lifecycle is event-scoped"), so any experience access kept
# event-scoped capabilities granted regardless of whether a real parent Event
# existed. These tests lock the corrected behavior directly against
# resolve_capabilities/assert_has_capability - no routes, no DB.

from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.core.capabilities import resolve_capabilities, has_capability
from app.core.policies import assert_has_capability
from app.models.enums import RoleType

from .helpers import make_user

# Roles whose ROLE_CAPABILITIES preset actually grants at least one of the
# four event-scoped capabilities discarded when event_id is falsy. No single
# role grants all four, so the regression/positive-scope cases are
# parametrized across the roles that do.
EVENT_SCOPED_CAPS_BY_ROLE = {
    RoleType.instructor: {"event:manage", "content:assign"},
    RoleType.player: {"play:access", "play:submit"},
}


@pytest.mark.parametrize(
    "role,event_scoped_caps", EVENT_SCOPED_CAPS_BY_ROLE.items()
)
def test_no_event_context_excludes_event_scoped_caps(role, event_scoped_caps):
    """
    Regression guard. This is the exact behavior the event_id=experience_id
    alias broke: a role that nominally has event-scoped capabilities must
    lose them when there is no real event, even though a real experience_id
    is present.
    """
    caps = resolve_capabilities(
        user=make_user(role),
        org_id=uuid4(),
        event_id=None,
        experience_id=uuid4(),
    )
    assert not (caps & event_scoped_caps)


@pytest.mark.parametrize(
    "role,event_scoped_caps", EVENT_SCOPED_CAPS_BY_ROLE.items()
)
def test_event_context_includes_event_scoped_caps(role, event_scoped_caps):
    """
    Positive scope. Proves the scope actually resolves capabilities in, not
    just that everything gets pruned unconditionally.
    """
    caps = resolve_capabilities(
        user=make_user(role),
        org_id=uuid4(),
        event_id=uuid4(),
        experience_id=uuid4(),
    )
    assert event_scoped_caps <= caps


def test_no_event_context_leaves_unrelated_caps_untouched():
    """
    Scope isolation. Pruning on a missing event_id is targeted to event-bound
    capabilities, not a blanket wipe of everything the role grants.
    """
    caps = resolve_capabilities(
        user=make_user(RoleType.instructor),
        org_id=uuid4(),
        event_id=None,
        experience_id=uuid4(),
    )
    assert "org:read" in caps
    assert "teams:read" in caps
    # sanity: the event-scoped caps are still pruned in this same call
    assert "event:manage" not in caps


def test_experience_id_is_not_treated_as_event_id():
    """
    Alias-specific guard, at the resolve_capabilities boundary. A real
    experience_id must never be mistaken for a real event_id.
    """
    caps = resolve_capabilities(
        user=make_user(RoleType.instructor),
        org_id=uuid4(),
        event_id=None,
        experience_id=uuid4(),
    )
    assert "event:manage" not in caps
    assert "content:assign" not in caps


def test_assert_has_capability_scope_dict_does_not_alias_experience_id():
    """
    Same guard at the exact site the bug lived: assert_has_capability's scope
    normalizer used to fold scope["experience_id"] into event_id. Under that
    bug, passing only an experience_id in scope would have let an
    event-scoped capability check pass with no real event present.
    """
    user = make_user(RoleType.instructor)

    # experience:read is granted flatly by role regardless of scope - sanity
    # check the scope dict is still accepted and doesn't raise on its own.
    assert_has_capability(
        user=user,
        capability="experience:read",
        scope={"experience_id": uuid4()},
    )

    # event:manage requires a real event context. Passing only experience_id
    # must NOT satisfy it.
    with pytest.raises(HTTPException):
        assert_has_capability(
            user=user,
            capability="event:manage",
            scope={"experience_id": uuid4()},
        )


def test_super_admin_wildcard_ignores_scope():
    """
    super_admin's wildcard grants everything regardless of scope.
    """
    caps = resolve_capabilities(
        user=make_user(RoleType.super_admin),
        org_id=None,
        event_id=None,
        experience_id=None,
    )
    assert caps == {"*"}
    assert has_capability(caps, "event:manage")
    assert has_capability(caps, "anything:at-all")
