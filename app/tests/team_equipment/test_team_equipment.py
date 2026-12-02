# Range equipment given to teams, and rangeplay's teams.csv.

from app.models.enums import RoleType

from .helpers import join, make_firewall, make_org, make_team, make_user


def test_give_take_and_move_equipment(client, db, auth_as):
    org = make_org(db)
    teacher = make_user(db, RoleType.instructor, org)
    red, blue = make_team(db, org, "Red"), make_team(db, org, "Blue")
    fw1, fw2 = make_firewall(db, 101), make_firewall(db, 102)
    db.commit()
    auth_as(teacher)

    res = client.put(f"/api/teams/{red.id}/equipment", json={"asset_ids": [str(fw1.id), str(fw2.id)]})
    assert res.status_code == 200, res.text
    assert [e["seat"] for e in res.json()] == [101, 102]

    # Giving fw2 to Blue takes it off Red.
    res = client.put(f"/api/teams/{blue.id}/equipment", json={"asset_ids": [str(fw2.id)]})
    assert [e["name"] for e in res.json()] == [fw2.name]
    red_now = client.get(f"/api/teams/{red.id}/equipment").json()
    assert [e["name"] for e in red_now] == [fw1.name]

    # An empty list takes everything off.
    assert client.put(f"/api/teams/{red.id}/equipment", json={"asset_ids": []}).json() == []


def test_teams_csv_is_rangeplays_format(client, db, auth_as):
    org = make_org(db)
    teacher = make_user(db, RoleType.instructor, org)
    red = make_team(db, org, "Red Team")
    other = make_team(db, org, "Blue")
    fw1, fw2, fw3 = make_firewall(db, 104), make_firewall(db, 201), make_firewall(db, 105)
    db.commit()
    auth_as(teacher)
    client.put(f"/api/teams/{red.id}/equipment", json={"asset_ids": [str(fw1.id), str(fw3.id)]})
    client.put(f"/api/teams/{other.id}/equipment", json={"asset_ids": [str(fw2.id)]})

    res = client.get("/api/range/teams.csv")
    assert res.status_code == 200
    lines = [ln for ln in res.text.splitlines() if not ln.startswith("#")]
    assert lines == ["blue,201", "red_team,104", "red_team,105"]


def test_another_orgs_team_is_hidden_and_its_device_cannot_be_taken(client, db, auth_as):
    org_a, org_b = make_org(db), make_org(db)
    teacher_a = make_user(db, RoleType.instructor, org_a)
    teacher_b = make_user(db, RoleType.instructor, org_b)
    team_a, team_b = make_team(db, org_a), make_team(db, org_b)
    fw = make_firewall(db, 106)
    db.commit()

    auth_as(teacher_a)
    assert client.put(f"/api/teams/{team_a.id}/equipment", json={"asset_ids": [str(fw.id)]}).status_code == 200

    auth_as(teacher_b)
    seen = {e["id"]: e for e in client.get("/api/range/equipment").json()}
    assert seen[str(fw.id)]["team_name"] is None
    assert seen[str(fw.id)]["status"].endswith("(taken)")
    res = client.put(f"/api/teams/{team_b.id}/equipment", json={"asset_ids": [str(fw.id)]})
    assert res.status_code == 409
    # Nor can B touch A's team at all.
    assert client.get(f"/api/teams/{team_a.id}/equipment").status_code == 403


def test_players_cannot_manage_equipment(client, db, auth_as):
    org = make_org(db)
    player = make_user(db, RoleType.player, org)
    team = make_team(db, org)
    db.commit()
    auth_as(player)
    assert client.put(f"/api/teams/{team.id}/equipment", json={"asset_ids": []}).status_code == 403
    assert client.get("/api/range/equipment").status_code == 403
    assert client.get("/api/range/teams.csv").status_code == 403


def test_my_teams_shows_teammates_and_equipment(client, db, auth_as):
    org = make_org(db)
    teacher = make_user(db, RoleType.instructor, org)
    p1, p2 = make_user(db, RoleType.player, org), make_user(db, RoleType.player, org)
    team = make_team(db, org, "Red")
    join(db, team, p1)
    join(db, team, p2)
    fw = make_firewall(db, 107)
    db.commit()
    auth_as(teacher)
    client.put(f"/api/teams/{team.id}/equipment", json={"asset_ids": [str(fw.id)]})

    auth_as(p1)
    mine = client.get("/api/me/teams").json()
    assert len(mine) == 1
    assert sorted(mine[0]["members"]) == sorted([p1.username, p2.username])
    assert mine[0]["equipment"][0]["seat_network"] == "192.168.107.0/24"
