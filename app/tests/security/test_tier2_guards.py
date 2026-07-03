#/app/tests/security/test_tier2_guards.py
#
# Tier 2 smoke: the experience-scoped read routes that previously had NO auth
# dependency at all now require authentication. Fail-first against pre-Tier-2
# code (they answered 200/404); after the fix they answer 401 unauthenticated.
#
# The heavy cross-org contract (org-A denied org-B, super_admin bypass) is
# locked generically by tests/security/test_tenant_isolation.py — these Tier 2
# routes all delegate to require_same_org, so they inherit it.

import uuid

import pytest


def _tid() -> str:
    return str(uuid.uuid4())


FORMERLY_NO_AUTH_EXPERIENCE_READS = [
    ("get", f"/api/read/experiences/{_tid()}/dimensions"),
    ("get", f"/api/read/sensors/by-experience/{_tid()}"),
    ("get", f"/api/read/experiences/{_tid()}/validation"),
]


@pytest.mark.parametrize("method,path", FORMERLY_NO_AUTH_EXPERIENCE_READS)
def test_experience_read_requires_authentication(
    unauthenticated, client, method, path
):
    resp = getattr(client, method)(path)
    assert resp.status_code == 401, (
        f"{method.upper()} {path} returned {resp.status_code}, "
        f"expected 401 (experience-scoped read reachable without authentication)"
    )
