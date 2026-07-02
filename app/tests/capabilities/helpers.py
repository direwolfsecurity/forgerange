from types import SimpleNamespace

from app.models.enums import RoleType


def make_user(role: RoleType) -> SimpleNamespace:
    """
    Minimal duck-typed user for resolve_capabilities/assert_has_capability:
    both only ever read `.role` off the user they're given.
    """
    return SimpleNamespace(role=role)
