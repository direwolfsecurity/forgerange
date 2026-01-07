import pytest
from types import SimpleNamespace

@pytest.fixture
def actor_with_write():
    return SimpleNamespace(
        has_capability=lambda cap: cap == "experience:write"
    )

@pytest.fixture
def actor_read_only():
    return SimpleNamespace(
        has_capability=lambda cap: False
    )
