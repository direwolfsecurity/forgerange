#/app/tests/security/test_tenant_isolation.py
#
# Tier 1 golden coverage for the tenant-isolation decision:
#   - `admin` is org-scoped; only `super_admin` is cross-org.
#   - tenant-identity is enforced in the shared helpers, not per-route.
#
# All pure: require_same_org / scoped_query / assert_has_capability operate on
# duck-typed users (role + org_id), no DB, no routes. Each "denied" case fails
# against pre-fix code (the is_admin bypass / presence-only capability check).

import pytest
from fastapi import HTTPException

from app.core.security import require_same_org, scoped_query
from app.core.policies import assert_has_capability
from app.models.enums import RoleType

from .helpers import make_user, new_org_id


# ============================================================
# require_same_org — Finding 1 (is_admin bypass)
# ============================================================

def test_require_same_org_denies_admin_cross_org():
    org_a, org_b = new_org_id(), new_org_id()
    admin_a = make_user(RoleType.admin, org_id=org_a)
    with pytest.raises(HTTPException) as ei:
        require_same_org(org_b, admin_a)
    assert ei.value.status_code == 404


def test_require_same_org_allows_admin_same_org():
    org_a = new_org_id()
    admin_a = make_user(RoleType.admin, org_id=org_a)
    require_same_org(org_a, admin_a)  # no raise


def test_require_same_org_allows_instructor_same_org():
    org_a = new_org_id()
    instr = make_user(RoleType.instructor, org_id=org_a)
    require_same_org(org_a, instr)  # no raise


def test_require_same_org_denies_instructor_cross_org():
    org_a, org_b = new_org_id(), new_org_id()
    instr = make_user(RoleType.instructor, org_id=org_a)
    with pytest.raises(HTTPException):
        require_same_org(org_b, instr)


def test_require_same_org_super_admin_bypasses_any_org():
    # super_admin has no org and still passes for any resource org
    sa = make_user(RoleType.super_admin, org_id=None)
    require_same_org(new_org_id(), sa)  # no raise


# ============================================================
# assert_has_capability — Finding 2 (scope-identity)
# ============================================================

def test_assert_capability_denies_admin_other_org():
    org_a, org_b = new_org_id(), new_org_id()
    admin_a = make_user(RoleType.admin, org_id=org_a)
    with pytest.raises(HTTPException) as ei:
        assert_has_capability(
            user=admin_a,
            capability="org:manage",
            org_id=org_b,
        )
    assert ei.value.status_code == 403


def test_assert_capability_allows_admin_own_org():
    org_a = new_org_id()
    admin_a = make_user(RoleType.admin, org_id=org_a)
    assert_has_capability(
        user=admin_a,
        capability="org:manage",
        org_id=org_a,
    )  # no raise


def test_assert_capability_super_admin_any_org():
    sa = make_user(RoleType.super_admin, org_id=None)
    assert_has_capability(
        user=sa,
        capability="org:manage",
        org_id=new_org_id(),
    )  # wildcard: no raise


def test_assert_capability_scope_dict_org_identity_enforced():
    # org_id delivered via the scope dict must be identity-checked too
    org_a, org_b = new_org_id(), new_org_id()
    admin_a = make_user(RoleType.admin, org_id=org_a)
    with pytest.raises(HTTPException):
        assert_has_capability(
            user=admin_a,
            capability="teams:write",
            scope={"org_id": str(org_b)},
        )


# ============================================================
# scoped_query — Finding 1 (collection scoping)
# ============================================================

class _FakeQuery:
    def __init__(self):
        self.filtered = False

    def filter(self, *args, **kwargs):
        self.filtered = True
        return self


class _FakeDB:
    def query(self, model):
        return _FakeQuery()


class _FakeModel:
    org_id = "org_id_col"


def test_scoped_query_super_admin_unfiltered():
    sa = make_user(RoleType.super_admin, org_id=None)
    q = scoped_query(_FakeDB(), _FakeModel, sa)
    assert q.filtered is False


def test_scoped_query_admin_is_org_filtered():
    admin_a = make_user(RoleType.admin, org_id=new_org_id())
    q = scoped_query(_FakeDB(), _FakeModel, admin_a)
    assert q.filtered is True


def test_scoped_query_instructor_is_org_filtered():
    instr = make_user(RoleType.instructor, org_id=new_org_id())
    q = scoped_query(_FakeDB(), _FakeModel, instr)
    assert q.filtered is True


def test_scoped_query_player_denied():
    player = make_user(RoleType.player, org_id=new_org_id())
    with pytest.raises(HTTPException) as ei:
        scoped_query(_FakeDB(), _FakeModel, player)
    assert ei.value.status_code == 403
