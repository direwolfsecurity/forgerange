from types import SimpleNamespace
from uuid import uuid4


def make_user(role, *, org_id=None, user_id=None):
    """
    Minimal duck-typed user for _can_view_session's capability branches
    (only .role/.org_id are read there) plus .id for the participant-
    ownership branch (_resolve_participant matches Participant.user_id).
    """
    return SimpleNamespace(id=user_id or uuid4(), role=role, org_id=org_id)


class FakeExperience:
    """_can_view_session only reads .id/.org_id off the experience — never
    queried from the DB, so a plain object is enough (no FK concerns)."""

    def __init__(self, *, org_id=None, id=None):
        self.id = id or uuid4()
        self.org_id = org_id
