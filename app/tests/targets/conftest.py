import pytest

from app.main import app
from app.core.security import get_current_user


@pytest.fixture
def auth_as():
    """
    Override the authenticated user for a test to a specific (role, org_id)
    actor, so capability + tenant-isolation behavior can be exercised. The
    root autouse override_auth injects a super_admin; this replaces it for
    the test body. Cleanup is handled by override_auth's teardown
    (dependency_overrides.clear()).
    """
    def _set(user):
        app.dependency_overrides[get_current_user] = lambda: user

    return _set
