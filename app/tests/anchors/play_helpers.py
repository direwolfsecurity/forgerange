# Shared setup for the player-facing anchor tests (test_play_*.py).
# conftest.py holds fixtures only (see docs/pytest_namespace_import_conventions),
# so the builders live here and are imported explicitly.

from types import SimpleNamespace
from uuid import uuid4

from app.models.enums import RoleType
from app.services import evidence_ingest

from .helpers import (
    make_anchor_context_requirement,
    make_experience,
    make_org,
    make_real_user,
    make_running_session,
    make_skill,
    make_skill_rule,
    make_user_participant,
)


class FakeLRS:
    """Records every statement instead of posting it."""

    def __init__(self):
        self.statements: list[dict] = []
        self.fail = False

    async def post_statement(self, statement):
        if self.fail:
            raise RuntimeError("LRS unavailable")
        self.statements.append(statement)
        return str(uuid4())


def install_fake_lrs(monkeypatch) -> FakeLRS:
    fake = FakeLRS()
    monkeypatch.setattr(evidence_ingest, "make_lrs_client", lambda: fake)
    return fake


def build_world(db, *, sessions: bool = True):
    """An org, an instructor, two players with a running session each."""
    org = make_org(db)
    exp = make_experience(db, org_id=org.id)
    instructor = make_real_user(db, RoleType.instructor, org.id)
    a_user = make_real_user(db, RoleType.player, org.id)
    b_user = make_real_user(db, RoleType.player, org.id)
    a = make_user_participant(db, a_user)
    b = make_user_participant(db, b_user)
    skill = make_skill(db)
    make_skill_rule(db, skill.id, {})
    world = SimpleNamespace(
        org=org, exp=exp, instructor=instructor, skill=skill,
        a_user=a_user, b_user=b_user, a=a, b=b,
        a_session=None, b_session=None,
    )
    if sessions:
        world.a_session = make_running_session(db, exp.id, a.id)
        world.b_session = make_running_session(db, exp.id, b.id)
    return world


def author_anchor(client, auth_as, world, **fields):
    """Create an anchor through the real route as the instructor."""
    auth_as(world.instructor)
    body = {"experience_id": str(world.exp.id), "name": fields.get("key", "anchor")}
    body.update(fields)
    return client.post("/api/anchors", json=body)


def require_skill(db, anchor_id, skill_id):
    make_anchor_context_requirement(db, anchor_id=anchor_id, skill_id=skill_id)
