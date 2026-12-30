"""A brand-new event: the white cell's pages work before anything is saved."""

import pytest

from .test_defense import _base, _running, checker, world  # noqa: F401  (fixtures)


@pytest.mark.parametrize("page", ["", "/sides", "/red-agents", "/red", "/injects", "/incidents", "/objectives"])
def test_the_white_cell_can_open_every_section(client, auth_as, world, page):  # noqa: F811
    auth_as(world["teacher"])
    assert client.get(_base(world) + page).status_code == 200


def test_players_see_nothing_yet(client, auth_as, world):  # noqa: F811
    auth_as(world["alice"])
    for page in ("", "/sides", "/injects", "/incidents"):
        assert client.get(_base(world) + page).status_code == 404


def test_a_red_side_and_token_need_no_saved_setup(client, auth_as, world):  # noqa: F811
    auth_as(world["teacher"])
    zeta = str(world["zeta"].id)
    assert client.put(_base(world) + f"/sides/{zeta}", json={"side": "red"}).status_code == 200
    answer = client.post(_base(world) + "/red-agents", json={"red_team_id": zeta, "handle": "viper"})
    assert answer.status_code == 200


def _remove(client, world, team):  # noqa: F811
    return client.delete(f"/api/events/{world['event'].id}/teams/{world[team].id}")


def test_a_team_can_be_removed_before_the_start(client, auth_as, world):  # noqa: F811
    auth_as(world["teacher"])
    assert _remove(client, world, "zeta").status_code == 204
    assert [t["name"] for t in client.get(_base(world) + "/sides").json()] == ["Acme"]


def test_a_team_with_flags_or_a_started_event_is_kept(client, auth_as, world, db, checker):  # noqa: F811
    auth_as(world["teacher"])
    body = {"kind": "flag", "team_id": str(world["acme"].id), "box": "www", "question": "User flag", "points": 25}
    assert client.post(_base(world) + "/objectives", json=body).status_code == 201
    assert _remove(client, world, "acme").status_code == 409
    _running(client, auth_as, world, db)
    assert _remove(client, world, "zeta").status_code == 409
