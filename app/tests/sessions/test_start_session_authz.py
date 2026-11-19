# Who may start a session on an experience (assert_can_play, used by
# POST /api/sessions/). play:* is event-scoped and is pruned when no event_id
# is passed, which used to refuse every non-admin player on an experience
# with no parent event.

from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.core.policies import assert_can_play
from app.models.enums import RoleType


def _user(role, org_id):
    return SimpleNamespace(id=uuid4(), role=role, org_id=org_id)


def _exp(*, org_id=None, state="operational", event_id=None):
    return SimpleNamespace(
        id=uuid4(), org_id=org_id, lifecycle_state=state, event_id=event_id
    )


def _refused(user, exp, capability="play:access"):
    with pytest.raises(HTTPException) as exc:
        assert_can_play(user=user, experience=exp, capability=capability)
    assert exc.value.status_code == 403


def test_a_player_may_start_on_their_own_orgs_experience():
    org = uuid4()
    assert_can_play(user=_user(RoleType.player, org), experience=_exp(org_id=org, state="draft"))


def test_a_player_may_not_start_on_another_orgs_experience():
    _refused(_user(RoleType.player, uuid4()), _exp(org_id=uuid4(), state="operational"))


def test_a_player_may_start_on_an_operational_global_experience():
    assert_can_play(
        user=_user(RoleType.player, uuid4()), experience=_exp(org_id=None, state="operational")
    )


def test_a_draft_global_experience_is_not_playable():
    for state in ("draft", "measurable", "publishable", "archived"):
        _refused(_user(RoleType.player, uuid4()), _exp(org_id=None, state=state))


def test_a_role_without_play_cannot_start():
    org = uuid4()
    _refused(_user(RoleType.observer, org), _exp(org_id=org))


def test_play_submit_is_resolved_the_same_way():
    org = uuid4()
    assert_can_play(
        user=_user(RoleType.player, org), experience=_exp(org_id=org), capability="play:submit"
    )
    _refused(_user(RoleType.player, uuid4()), _exp(org_id=org), capability="play:submit")


def test_an_experience_in_an_event_resolves_in_event_scope():
    org = uuid4()
    exp = _exp(org_id=org, event_id=uuid4())
    assert_can_play(user=_user(RoleType.player, org), experience=exp)
    _refused(_user(RoleType.player, uuid4()), exp)  # other org, same event scope


def test_super_admin_is_unrestricted():
    assert_can_play(
        user=_user(RoleType.super_admin, None), experience=_exp(org_id=uuid4(), state="draft")
    )
