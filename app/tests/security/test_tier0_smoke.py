#/app/tests/security/test_tier0_smoke.py
#
# Tier 0 authentication smoke tests. These routes previously had NO auth
# dependency at all (targets + subresources, read/frameworks) — an
# unauthenticated caller could reach them. Each test removes the autouse auth
# override so the REAL get_current_user/require_roles dependency runs, then
# asserts the route rejects the unauthenticated request with 401.
#
# Fail-first: against pre-fix code these return 200/404/422 (the handler ran
# without auth). After the fix they return 401.

import uuid

import pytest

from app.main import app
from app.core.security import get_current_user


@pytest.fixture
def unauthenticated():
    """
    Drop the autouse auth override for the duration of a test so the real
    authentication dependency executes. TestClient sends no session cookie,
    so authenticated routes must answer 401.
    """
    saved = app.dependency_overrides.pop(get_current_user, None)
    try:
        yield
    finally:
        if saved is not None:
            app.dependency_overrides[get_current_user] = saved


def _tid() -> str:
    return str(uuid.uuid4())


# (method, path, needs_json_body)
TARGET_ROUTES = [
    ("get", f"/api/targets/{_tid()}", False),
    ("put", f"/api/targets/{_tid()}", True),
    ("delete", f"/api/targets/{_tid()}", False),
    ("get", f"/api/targets/{_tid()}/cves", False),
    ("post", f"/api/targets/{_tid()}/cves", True),
    ("delete", f"/api/targets/{_tid()}/cves/{_tid()}", False),
    ("get", f"/api/targets/{_tid()}/ics", False),
    ("put", f"/api/targets/{_tid()}/ics", True),
    ("get", f"/api/targets/{_tid()}/industries", False),
    ("put", f"/api/targets/{_tid()}/industries", True),
    ("get", f"/api/targets/{_tid()}/mitre", False),
    ("put", f"/api/targets/{_tid()}/mitre", True),
    ("get", f"/api/targets/{_tid()}/proxmox", False),
    ("post", f"/api/targets/{_tid()}/proxmox/refresh", False),
    ("get", f"/api/targets/{_tid()}/scoring", False),
    ("put", f"/api/targets/{_tid()}/scoring", True),
    ("get", f"/api/targets/{_tid()}/services", False),
    ("post", f"/api/targets/{_tid()}/services", True),
    ("delete", f"/api/targets/{_tid()}/services/{_tid()}", False),
]

OTHER_UNGUARDED_ROUTES = [
    ("get", "/api/read/frameworks", False),
]


@pytest.mark.parametrize(
    "method,path,needs_body", TARGET_ROUTES + OTHER_UNGUARDED_ROUTES
)
def test_route_requires_authentication(
    unauthenticated, client, method, path, needs_body
):
    kwargs = {"json": {}} if needs_body else {}
    resp = getattr(client, method)(path, **kwargs)
    assert resp.status_code == 401, (
        f"{method.upper()} {path} returned {resp.status_code}, "
        f"expected 401 (route reachable without authentication)"
    )
