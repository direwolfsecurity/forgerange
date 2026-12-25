# A player is on one team at a time, and a teacher can set a player's password.

from app.core.security import verify_password
from app.models import TeamMember
from app.models.enums import RoleType

from .helpers import join, make_org, make_team, make_user


def _teams_of(db, user):
    return {m.team_id for m in db.query(TeamMember).filter(TeamMember.user_id == user.id)}


def _setup(db):
    org = make_org(db)
    teacher = make_user(db, RoleType.instructor, org)
    player = make_user(db, RoleType.player, org)
    old, new = make_team(db, org, "Old team"), make_team(db, org, "New team")
    join(db, old, player)
    db.commit()
    return org, teacher, player, old, new


def test_a_player_moves_instead_of_joining_a_second_team(client, db, auth_as):
    org, teacher, player, old, new = _setup(db)
    auth_as(teacher)
    url = f"/api/teams/{new.id}/members"

    res = client.post(url, json={"user_id": str(player.id)})
    assert res.status_code == 409 and "Old team" in res.json()["detail"]
    assert _teams_of(db, player) == {old.id}

    res = client.post(url, json={"user_id": str(player.id), "move": True})
    assert res.status_code == 201, res.text
    assert _teams_of(db, player) == {new.id}
    assert client.get(f"/api/teams/{old.id}/members").json() == []  # an empty team is fine
    assert client.get(url).json()[0]["other_teams"] == []


def test_the_last_member_can_be_removed(client, db, auth_as):
    org, teacher, player, old, new = _setup(db)
    auth_as(teacher)
    member = client.get(f"/api/teams/{old.id}/members").json()[0]
    assert client.delete(f"/api/teams/{old.id}/members/{member['id']}").status_code == 204
    assert client.get(f"/api/teams/{old.id}/members").json() == []
    assert client.get(f"/api/teams/{old.id}").status_code == 200


def test_a_player_already_on_two_teams_is_pointed_out(client, db, auth_as):
    org, teacher, player, old, new = _setup(db)
    join(db, new, player)
    db.commit()
    auth_as(teacher)
    row = client.get(f"/api/teams/{new.id}/members").json()[0]
    assert row["other_teams"] == ["Old team"] and row["user"]["role"] == "player"


def test_teachers_can_be_on_several_teams(client, db, auth_as):
    org, teacher, player, old, new = _setup(db)
    auth_as(teacher)
    for team in (old, new):
        assert client.post(f"/api/teams/{team.id}/members", json={"user_id": str(teacher.id)}).status_code == 201
    assert _teams_of(db, teacher) == {old.id, new.id}


def test_a_teacher_sets_a_players_password(client, db, auth_as):
    org, teacher, player, old, new = _setup(db)
    other = make_user(db, RoleType.instructor, org)
    player.must_change_password = True
    db.commit()
    auth_as(teacher)
    assert client.put(f"/api/users/{player.id}/password", json={"password": "short"}).status_code == 422
    assert client.put(f"/api/users/{player.id}/password", json={"password": "a-new-password"}).status_code == 204
    db.refresh(player)
    assert verify_password("a-new-password", player.password_hash) and player.must_change_password is False
    assert client.put(f"/api/users/{other.id}/password", json={"password": "a-new-password"}).status_code == 403
    auth_as(player)
    assert client.put(f"/api/users/{player.id}/password", json={"password": "a-new-password"}).status_code == 403


def test_only_a_super_admin_sets_an_admins_password(client, db, auth_as):
    org = make_org(db)
    admin, target = make_user(db, RoleType.admin, org), make_user(db, RoleType.super_admin, org)
    db.commit()
    auth_as(admin)
    assert client.put(f"/api/users/{target.id}/password", json={"password": "a-new-password"}).status_code == 403
