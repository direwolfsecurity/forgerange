#/app/tests/capabilities/test_nav_capabilities.py
#
# Golden coverage for resolve_nav_capabilities (Frontend Tier A, A1): the
# coarse, nav/affordance-gating capability set consumed by GET
# /api/me/capabilities. Distinct from resolve_capabilities' scope-identity
# behavior (locked in test_scope_resolution.py) — this function prunes only by
# org context, never by event/experience/team context, so a role's event/team
# capabilities remain visible for nav purposes with no resource selected.

from uuid import uuid4

from app.core.capabilities import resolve_nav_capabilities
from app.models.enums import RoleType

from .helpers import make_user


def test_instructor_keeps_event_manage_with_no_org_context():
    """
    The exact trap this function exists to avoid: resolve_capabilities would
    strip event:manage here (no event_id passed); resolve_nav_capabilities
    must not, since event/team context isn't pruned for nav purposes.
    """
    caps = resolve_nav_capabilities(user=make_user(RoleType.instructor))
    assert "event:manage" in caps


def test_instructor_loses_org_scoped_caps_with_no_org_context():
    caps = resolve_nav_capabilities(user=make_user(RoleType.instructor))
    assert "org:read" not in caps
    assert "org:manage" not in caps
    assert "infra:read" not in caps
    assert "infra:write" not in caps


def test_instructor_keeps_org_scoped_caps_with_org_context():
    caps = resolve_nav_capabilities(
        user=make_user(RoleType.instructor), org_id=uuid4()
    )
    assert "org:read" in caps
    # event/team-scoped caps are still present regardless of org context
    assert "event:manage" in caps


def test_super_admin_wildcard_regardless_of_org():
    caps = resolve_nav_capabilities(user=make_user(RoleType.super_admin))
    assert caps == {"*"}
