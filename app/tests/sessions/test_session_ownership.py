# app/tests/sessions/test_session_ownership.py
#
# Ownership enforcement for GET /api/sessions/{id}/status and the console
# relay — both share _can_view_session (app/routes/sessions.py). This is
# where the arc's own flagged "ownership enforcement unbuilt" item lands;
# these are its golden cases.

from uuid import uuid4

from sqlalchemy.orm import Session

from app.models.enums import RoleType
from app.models.organization import Organization
from app.models.participant import Participant
from app.models.user import User
from app.routes.sessions import _can_view_session

from .helpers import FakeExperience, make_user


def _real_user(db: Session, *, role: RoleType, org_id=None) -> User:
    user = User(
        username=f"user-{uuid4()}",
        email=f"{uuid4()}@example.com",
        password_hash="x",
        role=role,
        org_id=org_id,
    )
    db.add(user)
    db.flush()
    return user


def _real_participant(db: Session, *, user_id) -> Participant:
    participant = Participant(type="user", user_id=user_id)
    db.add(participant)
    db.flush()
    return participant


def test_owning_participant_can_view(db: Session):
    user = _real_user(db, role=RoleType.player)
    participant = _real_participant(db, user_id=user.id)
    experience = FakeExperience(org_id=None)

    assert (
        _can_view_session(
            db, user, owning_participant_id=participant.id, experience=experience
        )
        is True
    )


def test_unrelated_participant_cannot_view(db: Session):
    user = _real_user(db, role=RoleType.player)
    _real_participant(db, user_id=user.id)  # a participant, but not the owner
    experience = FakeExperience(org_id=None)

    assert (
        _can_view_session(
            db, user, owning_participant_id=uuid4(), experience=experience
        )
        is False
    )


def test_super_admin_can_view_any_session():
    user = make_user(RoleType.super_admin, org_id=None)
    experience = FakeExperience(org_id=uuid4())

    assert (
        _can_view_session(
            None, user, owning_participant_id=uuid4(), experience=experience
        )
        is True
    )


def test_same_org_instructor_can_view(db: Session):
    org = Organization(name=f"org-{uuid4()}")
    db.add(org)
    db.flush()

    instructor = _real_user(db, role=RoleType.instructor, org_id=org.id)
    experience = FakeExperience(org_id=org.id)

    assert (
        _can_view_session(
            db, instructor, owning_participant_id=uuid4(), experience=experience
        )
        is True
    )


def test_different_org_instructor_cannot_view(db: Session):
    org_a = Organization(name=f"org-a-{uuid4()}")
    org_b = Organization(name=f"org-b-{uuid4()}")
    db.add_all([org_a, org_b])
    db.flush()

    instructor = _real_user(db, role=RoleType.instructor, org_id=org_a.id)
    experience = FakeExperience(org_id=org_b.id)

    assert (
        _can_view_session(
            db, instructor, owning_participant_id=uuid4(), experience=experience
        )
        is False
    )


def test_player_with_no_participant_and_no_capability_cannot_view(db: Session):
    user = _real_user(db, role=RoleType.player)
    experience = FakeExperience(org_id=None)

    assert (
        _can_view_session(
            db, user, owning_participant_id=uuid4(), experience=experience
        )
        is False
    )
