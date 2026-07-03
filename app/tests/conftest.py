# app/tests/conftest.py

import pytest
from sqlalchemy.orm import Session
from fastapi.testclient import TestClient

from app.db import engine
from app.main import app


from typing import Iterator
from sqlalchemy.orm import Session
from app.core.security import get_current_user
from app.db import get_db

@pytest.fixture(autouse=True)
def override_db(db: Session):
    def _get_db_override():
        yield db

    app.dependency_overrides[get_db] = _get_db_override
    yield
    app.dependency_overrides.pop(get_db, None)

@pytest.fixture(autouse=True)
def override_auth():
    """
    Automatically override authentication for all tests.
    """
    def _get_current_user_override():
        # Default to a privileged super_admin author: functional route tests
        # (authoring, validation) are not about tenant isolation, and tenant
        # rules now reject an org-less admin. Tenant behavior itself is locked
        # by the dedicated pure suite in tests/security/.
        return TestUser(capabilities={"experience:write"}, role="super_admin")

    app.dependency_overrides[get_current_user] = _get_current_user_override
    yield
    app.dependency_overrides.clear()


class TestUser:
    """
    Minimal authenticated user for tests.
    Matches the auth/security contract.
    """
    def __init__(self, *, capabilities, role="admin", org_id=None):
        self.capabilities = set(capabilities)
        self.role = role
        self.org_id = org_id

    def has_capability(self, capability: str) -> bool:
        return capability in self.capabilities


@pytest.fixture
def db() -> Iterator[Session]:
    connection = engine.connect()
    transaction = connection.begin()
    session = Session(bind=connection)

    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()



@pytest.fixture
def client() -> TestClient:
    """
    FastAPI test client.
    """
    return TestClient(app)


class TestActor:
    """
    Composite test actor:
    - capability-aware (policy)
    - DB-backed (direct setup)
    - HTTP-capable (API interaction)
    """

    def __init__(self, *, db: Session, client: TestClient, capabilities: set[str]):
        self.db = db
        self.client = client
        self._capabilities = set(capabilities)

    # ----------------------------
    # Capability interface
    # ----------------------------
    def has_capability(self, capability: str) -> bool:
        return capability in self._capabilities

    # ----------------------------
    # HTTP convenience methods
    # ----------------------------
    def get(self, path: str, **kwargs):
        return self.client.get(path, **kwargs)

    def post(self, path: str, **kwargs):
        return self.client.post(path, **kwargs)

    def patch(self, path: str, **kwargs):
        return self.client.patch(path, **kwargs)

    def delete(self, path: str, **kwargs):
        return self.client.delete(path, **kwargs)

    def put(self, path, **kwargs):
        return self.client.put(path, **kwargs)


@pytest.fixture
def actor_with_write(db: Session, client: TestClient) -> TestActor:
    return TestActor(
        db=db,
        client=client,
        capabilities={"experience:write"},
    )


@pytest.fixture
def actor_read_only(db: Session, client: TestClient) -> TestActor:
    return TestActor(
        db=db,
        client=client,
        capabilities=set(),
    )
