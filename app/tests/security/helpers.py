from types import SimpleNamespace
from uuid import uuid4

from app.models.enums import RoleType


def make_user(role: RoleType, org_id=None) -> SimpleNamespace:
    """
    Minimal duck-typed user for the tenant-isolation helpers. require_same_org,
    scoped_query, resolve_capabilities, and assert_has_capability only read
    `.role` and `.org_id`.
    """
    return SimpleNamespace(role=role, org_id=org_id)


def new_org_id():
    return uuid4()
