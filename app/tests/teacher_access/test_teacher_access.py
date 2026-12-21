"""Menu plan step 1 (Tim, 2026-12-18): competition mode is per player, and
the teacher (who usually runs the white cell) gets the range section and
player password resets."""

from datetime import datetime, timezone

import pytest
from fastapi import HTTPException

from app.core.policies import assert_can_operate_range
from app.models.defense import EventDefense
from app.models.enums import RoleType
from app.models.event import Event
from app.models.event_team import EventTeam

from ..paths.helpers import make_org, make_team, make_user


@pytest.fixture
def world(db):
    org = make_org(db)
    teacher = make_user(db, RoleType.instructor, org)
    alice = make_user(db, RoleType.player, org)
    eve = make_user(db, RoleType.player, org)
    bob = make_user(db, RoleType.player, org)
    acme = make_team(db, org, alice, name="Acme")
    zeta = make_team(db, org, eve, name="Zeta")
    make_team(db, org, bob, name="Bystanders")
    return {"org": org, "teacher": teacher, "alice": alice, "eve": eve, "bob": bob,
            "acme": acme, "zeta": zeta}


def _event(db, world, teams, state, side="blue", name="Pickup"):
    event = Event(name=name, org_id=world["org"].id)
    db.add(event)
    db.flush()
    for team in teams:
        db.add(EventTeam(event_id=event.id, team_id=team.id, side=side))
    db.add(EventDefense(event_id=event.id, weights={}, round_minutes=15, board_visible=True,
                        state=state, last_round=3, started_at=datetime.now(timezone.utc)))
    db.flush()
    return event


# ------------------------------------------------------------ competition mode is per player

def test_only_players_in_the_running_event_see_it(client, auth_as, world, db):
    event = _event(db, world, [world["acme"]], "running", side="red")
    auth_as(world["alice"])
    rows = client.get("/api/me/live-events").json()
    assert [r["event_id"] for r in rows] == [str(event.id)]
    assert rows[0]["side"] == "red" and rows[0]["state"] == "running" and rows[0]["round"] == 3
    for other in ("eve", "bob", "teacher"):
        auth_as(world[other])
        assert client.get("/api/me/live-events").json() == []


def test_paused_counts_setup_and_ended_do_not(client, auth_as, world, db):
    _event(db, world, [world["acme"]], "paused", name="Paused")
    _event(db, world, [world["acme"]], "setup", name="Not started")
    _event(db, world, [world["acme"]], "ended", name="Over")
    auth_as(world["alice"])
    assert [r["event_name"] for r in client.get("/api/me/live-events").json()] == ["Paused"]


def test_two_live_events_both_listed(client, auth_as, world, db):
    _event(db, world, [world["acme"]], "running", name="One")
    _event(db, world, [world["acme"], world["zeta"]], "running", name="Two")
    auth_as(world["alice"])
    assert sorted(r["event_name"] for r in client.get("/api/me/live-events").json()) == ["One", "Two"]


# ------------------------------------------------------------ teacher runs the range

def test_teacher_and_admin_operate_the_range_players_do_not(world, db):
    org = world["org"]
    assert_can_operate_range(world["teacher"]) is None
    assert_can_operate_range(make_user(db, RoleType.admin, org)) is None
    with pytest.raises(HTTPException):
        assert_can_operate_range(world["alice"])
    with pytest.raises(HTTPException):
        assert_can_operate_range(make_user(db, RoleType.observer, org))


# ------------------------------------------------------------ teacher resets player passwords

def test_teacher_lists_the_class_and_resets_a_player(client, auth_as, world, db):
    auth_as(world["teacher"])
    names = {u["username"] for u in client.get("/api/users").json()}
    assert world["alice"].username in names
    answer = client.put(f"/api/users/{world['alice'].id}/password", json={"password": "a-new-pass-123"})
    assert answer.status_code == 204, answer.text
    code = client.post(f"/api/users/{world['eve'].id}/setup-code")
    assert code.status_code == 200, code.text
    db.refresh(world["eve"])
    assert world["eve"].must_change_password is True


def test_teacher_cannot_reset_staff_or_another_school(client, auth_as, world, db):
    other_teacher = make_user(db, RoleType.instructor, world["org"])
    stranger = make_user(db, RoleType.player, make_org(db))
    auth_as(world["teacher"])
    for target in (other_teacher, stranger):
        assert client.put(f"/api/users/{target.id}/password", json={"password": "x-123456789"}).status_code == 403
        assert client.post(f"/api/users/{target.id}/setup-code").status_code == 403


def test_players_cannot_reset_anyone(client, auth_as, world, db):
    auth_as(world["alice"])
    assert client.put(f"/api/users/{world['eve'].id}/password", json={"password": "x-123456789"}).status_code == 403


# ------------------------------------------------------------ the live strip

def test_white_cell_sees_live_events_it_runs_players_do_not(client, auth_as, world, db):
    _event(db, world, [world["acme"]], "running", name="Live one")
    _event(db, world, [world["acme"]], "ended", name="Over")
    auth_as(world["teacher"])
    rows = client.get("/api/defense/live").json()
    assert [r["event_name"] for r in rows] == ["Live one"]
    assert rows[0]["team_id"] is None and rows[0]["next_round_at"] is not None
    auth_as(world["alice"])
    assert client.get("/api/defense/live").json() == []
    other_teacher = make_user(db, RoleType.instructor, make_org(db))
    auth_as(other_teacher)
    assert client.get("/api/defense/live").json() == []


def test_paused_event_has_no_next_round(client, auth_as, world, db):
    _event(db, world, [world["acme"]], "paused", name="Paused")
    auth_as(world["alice"])
    row = client.get("/api/me/live-events").json()[0]
    assert row["state"] == "paused" and row["next_round_at"] is None
