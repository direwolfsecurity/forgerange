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


# ---------------------------------------------------------------------------
# Global experiences (org_id is None): scoped by the session participant's
# org. A None org_id used to skip the org check, so any instructor anywhere
# could open any session on a global experience.
# ---------------------------------------------------------------------------

def _org(db: Session) -> Organization:
    org = Organization(name=f"org-{uuid4()}")
    db.add(org)
    db.flush()
    return org


def _player_session_owner(db: Session, org_id) -> Participant:
    """A user participant as the app creates them: org on the user only."""
    player = _real_user(db, role=RoleType.player, org_id=org_id)
    return _real_participant(db, user_id=player.id)


def test_global_experience_other_org_instructor_cannot_view(db: Session):
    org_a, org_b = _org(db), _org(db)
    owner = _player_session_owner(db, org_b.id)
    instructor = _real_user(db, role=RoleType.instructor, org_id=org_a.id)

    assert (
        _can_view_session(
            db,
            instructor,
            owning_participant_id=owner.id,
            experience=FakeExperience(org_id=None),
        )
        is False
    )


def test_global_experience_same_org_instructor_can_view(db: Session):
    org = _org(db)
    owner = _player_session_owner(db, org.id)
    instructor = _real_user(db, role=RoleType.instructor, org_id=org.id)

    assert (
        _can_view_session(
            db,
            instructor,
            owning_participant_id=owner.id,
            experience=FakeExperience(org_id=None),
        )
        is True
    )


def test_global_experience_uses_participant_org_when_it_is_set(db: Session):
    org_a, org_b = _org(db), _org(db)
    npc = Participant(type="org-npc", org_id=org_b.id)
    db.add(npc)
    db.flush()

    for org, expected in ((org_a, False), (org_b, True)):
        instructor = _real_user(db, role=RoleType.instructor, org_id=org.id)
        assert (
            _can_view_session(
                db,
                instructor,
                owning_participant_id=npc.id,
                experience=FakeExperience(org_id=None),
            )
            is expected
        )


def test_global_experience_unknown_or_orgless_participant_is_not_viewable(
    db: Session,
):
    org = _org(db)
    instructor = _real_user(db, role=RoleType.instructor, org_id=org.id)
    orgless_owner = _player_session_owner(db, None)

    for participant_id in (uuid4(), orgless_owner.id):
        assert (
            _can_view_session(
                db,
                instructor,
                owning_participant_id=participant_id,
                experience=FakeExperience(org_id=None),
            )
            is False
        )


def test_global_experience_owner_and_super_admin_still_can_view(db: Session):
    org = _org(db)
    player = _real_user(db, role=RoleType.player, org_id=org.id)
    owner = _real_participant(db, user_id=player.id)
    experience = FakeExperience(org_id=None)

    assert _can_view_session(
        db, player, owning_participant_id=owner.id, experience=experience
    )
    assert _can_view_session(
        db,
        make_user(RoleType.super_admin),
        owning_participant_id=owner.id,
        experience=experience,
    )
