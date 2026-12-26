import pytest

from app.core.security import get_current_user
from app.main import app
from app.services import login_guard


@pytest.fixture(autouse=True)
def real_logins(override_auth, monkeypatch):
    """Real sessions, and nobody's wrong guesses from another test."""
    app.dependency_overrides.pop(get_current_user)
    monkeypatch.setattr(login_guard, "guesses", login_guard.Guesses())
