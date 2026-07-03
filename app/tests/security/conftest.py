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
