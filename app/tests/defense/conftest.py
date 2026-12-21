import pytest

from app.main import app
from app.core.security import get_current_user


@pytest.fixture
def auth_as():
    """Act as a specific user for the test body (see tests/learn/conftest.py)."""
    def _set(user):
        app.dependency_overrides[get_current_user] = lambda: user

    return _set
