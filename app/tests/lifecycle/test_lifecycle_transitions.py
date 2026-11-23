# Lifecycle transition harness (was scripts/assert_lifecycle_transitions.py,
# which logged in to the live API with a stored password, created a draft in
# the live DB, and skipped every positive-path check because that draft never
# became measurable). Here the experience is built in the rolled-back db
# fixture and validation is stubbed where the facets are not the subject.
#
# Asserts: validation-gated entry (422); adjacent-only (400); happy path;
# idempotency by request_id; optimistic concurrency (409); cached state;
# audit trail.

from uuid import uuid4

import pytest

from app.core.security import get_current_user
from app.main import app
from app.models.enums import ExperienceMode
from app.models.experience import Experience
from app.models.organization import Organization
from app.models.user import User
from app.models.enums import RoleType


@pytest.fixture(autouse=True)
def persisted_actor(db):
    """The transition route records actor_user_id, so the actor must be a real
    user row (the root autouse override is a bare TestUser with no id)."""
    user = User(
        username=f"user-{uuid4()}",
        email=f"{uuid4()}@example.com",
        password_hash="x",
        role=RoleType.super_admin,
    )
    db.add(user)
    db.flush()
    app.dependency_overrides[get_current_user] = lambda: user
    yield user


def _experience(db, state="draft"):
    # The audit row records actor_org_id (NOT NULL), so the experience needs an org.
    org = Organization(name=f"Org-{uuid4().hex[:8]}")
    db.add(org)
    db.flush()
    exp = Experience(
        name=f"Exp-{uuid4().hex[:8]}",
        mode=ExperienceMode.learn,
        lifecycle_state=state,
        org_id=org.id,
    )
    db.add(exp)
    db.flush()
    return exp


def _stub_validation(monkeypatch, **can_enter):
    monkeypatch.setattr(
        "app.routes.experience_lifecycle.validate_experience",
        lambda db, experience_id: {"can_enter": can_enter},
    )


def _go(client, exp_id, to_state, **extra):
    return client.post(
        f"/api/experiences/{exp_id}/lifecycle/transition",
        json={"to_state": to_state, **extra},
    )


def test_entry_is_gated_by_validation(client, db):
    exp = _experience(db)  # a bare draft: no facets, so not measurable
    res = _go(client, exp.id, "measurable", expected_from_state="draft")
    assert res.status_code == 422, res.text


def test_only_adjacent_transitions_are_allowed(client, db, monkeypatch):
    _stub_validation(monkeypatch, operational=True)
    exp = _experience(db, "measurable")
    res = _go(client, exp.id, "operational", expected_from_state="measurable")
    assert res.status_code == 400, res.text


def test_happy_path_concurrency_state_and_audit(client, db, monkeypatch):
    _stub_validation(monkeypatch, publishable=True)
    exp = _experience(db, "measurable")

    t1 = _go(client, exp.id, "publishable", expected_from_state="measurable")
    assert t1.status_code == 200, t1.text

    # A fresh request from the stale state loses the race.
    stale = _go(client, exp.id, "publishable", expected_from_state="measurable")
    assert stale.status_code == 409, stale.text

    state = client.get(f"/api/experiences/{exp.id}/lifecycle").json()
    assert state["current_state"] == "publishable"

    history = client.get(f"/api/experiences/{exp.id}/lifecycle/transitions").json()
    assert any(
        t["transition_id"] == t1.json()["transition_id"]
        for t in history["transitions"]
    )


def test_replaying_a_request_id_returns_the_original_transition(
    client, db, monkeypatch
):
    _stub_validation(monkeypatch, publishable=True)
    exp = _experience(db, "measurable")
    req_id = str(uuid4())

    t1 = _go(client, exp.id, "publishable", request_id=req_id)
    t2 = _go(client, exp.id, "publishable", request_id=req_id)

    assert t2.status_code == 200, t2.text
    assert t2.json()["transition_id"] == t1.json()["transition_id"]


def test_replay_with_the_original_body_also_returns_the_original(
    client, db, monkeypatch
):
    # A retrying client resends the identical body, expected_from_state included.
    _stub_validation(monkeypatch, publishable=True)
    exp = _experience(db, "measurable")
    req_id = str(uuid4())

    t1 = _go(client, exp.id, "publishable",
             expected_from_state="measurable", request_id=req_id)
    t2 = _go(client, exp.id, "publishable",
             expected_from_state="measurable", request_id=req_id)

    assert t2.status_code == 200, t2.text
    assert t2.json()["transition_id"] == t1.json()["transition_id"]
