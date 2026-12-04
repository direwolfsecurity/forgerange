# Classes: school -> class -> team -> player (migration 018).

from app.models.enums import RoleType

from .helpers import make_org, make_team, make_user


def _setup(db):
    org = make_org(db)
    teacher = make_user(db, RoleType.instructor, org)
    other_teacher = make_user(db, RoleType.instructor, org)
    s1 = make_user(db, RoleType.player, org)
    s2 = make_user(db, RoleType.player, org)
    db.commit()
    return org, teacher, other_teacher, s1, s2


def test_teacher_makes_a_class_and_runs_it(client, db, auth_as):
    org, teacher, other_teacher, s1, s2 = _setup(db)
    auth_as(teacher)

    res = client.post("/api/classes", json={
        "name": "Networking 1", "start_date": "2026-09-01", "end_date": "2027-06-10",
    })
    assert res.status_code == 201, res.text
    klass = res.json()
    assert klass["instructors"] == [teacher.username] and klass["can_manage"] is True
    cid = klass["id"]

    # Same name twice in one school is refused; bad dates too.
    assert client.post("/api/classes", json={"name": "Networking 1"}).status_code == 409
    assert client.post("/api/classes", json={
        "name": "Backwards", "start_date": "2026-09-01", "end_date": "2026-08-01",
    }).status_code == 422

    res = client.put(f"/api/classes/{cid}/members", json={
        "students": [str(s1.id), str(s2.id)], "instructors": [str(teacher.id)],
    })
    assert res.status_code == 200, res.text
    assert {p["username"] for p in res.json()["students"]} == {s1.username, s2.username}

    team = make_team(db, org)
    db.commit()
    res = client.put(f"/api/classes/{cid}/teams", json={"team_ids": [str(team.id)]})
    assert res.status_code == 200 and res.json()["teams"][0]["name"] == team.name
    db.refresh(team)
    assert str(team.class_id) == cid

    # The list shows counts.
    row = [c for c in client.get("/api/classes").json() if c["id"] == cid][0]
    assert row["student_count"] == 2 and row["team_count"] == 1 and row["when"] in ("current", "upcoming", "past")


def test_only_its_instructors_or_super_admin_change_a_class(client, db, auth_as):
    org, teacher, other_teacher, s1, s2 = _setup(db)
    auth_as(teacher)
    cid = client.post("/api/classes", json={"name": "Sec+ prep"}).json()["id"]

    # Another teacher in the school can see it but not change it.
    auth_as(other_teacher)
    res = client.get(f"/api/classes/{cid}")
    assert res.status_code == 200 and res.json()["can_manage"] is False
    assert client.put(f"/api/classes/{cid}", json={"name": "Mine now"}).status_code == 403
    assert client.delete(f"/api/classes/{cid}").status_code == 403

    # A student can't see the school's classes at all.
    auth_as(s1)
    assert client.get("/api/classes").status_code == 403
    assert client.get(f"/api/classes/{cid}").status_code == 403

    # Someone from another school can't either.
    outsider = make_user(db, RoleType.instructor, make_org(db))
    db.commit()
    auth_as(outsider)
    assert client.get(f"/api/classes/{cid}").status_code == 403
    assert all(c["id"] != cid for c in client.get("/api/classes").json())

    # The first teacher adds the second as instructor; now they can change it.
    auth_as(teacher)
    client.put(f"/api/classes/{cid}/members", json={
        "students": [], "instructors": [str(teacher.id), str(other_teacher.id)],
    })
    auth_as(other_teacher)
    assert client.put(f"/api/classes/{cid}", json={"notes": "Tuesdays"}).status_code == 200


def test_member_rules(client, db, auth_as):
    org, teacher, other_teacher, s1, s2 = _setup(db)
    auth_as(teacher)
    cid = client.post("/api/classes", json={"name": "Rules"}).json()["id"]

    def put(students, instructors):
        return client.put(f"/api/classes/{cid}/members", json={
            "students": [str(u.id) for u in students], "instructors": [str(u.id) for u in instructors],
        })

    assert put([s1], [teacher, s2]).status_code == 422        # a player can't teach
    assert put([s1], [teacher, s1]).status_code == 422        # not both at once
    assert put([s1], [other_teacher]).status_code == 409      # can't remove yourself
    stranger = make_user(db, RoleType.player, make_org(db))
    db.commit()
    assert put([s1, stranger], [teacher]).status_code == 422  # another school

    # A student can be in two classes; they see both.
    assert put([s1], [teacher]).status_code == 200
    cid2 = client.post("/api/classes", json={"name": "Rules 2"}).json()["id"]
    client.put(f"/api/classes/{cid2}/members", json={"students": [str(s1.id)], "instructors": [str(teacher.id)]})
    auth_as(s1)
    mine = client.get("/api/me/classes").json()
    assert {c["name"] for c in mine} == {"Rules", "Rules 2"}
    assert all(c["my_role"] == "student" and c["instructors"] == [teacher.username] for c in mine)


def test_a_team_is_in_one_class(client, db, auth_as):
    org, teacher, other_teacher, s1, s2 = _setup(db)
    team = make_team(db, org)
    db.commit()

    auth_as(teacher)
    a = client.post("/api/classes", json={"name": "A"}).json()["id"]
    b = client.post("/api/classes", json={"name": "B"}).json()["id"]
    client.put(f"/api/classes/{a}/teams", json={"team_ids": [str(team.id)]})

    # Moving it to B (teacher runs both) takes it out of A.
    client.put(f"/api/classes/{b}/teams", json={"team_ids": [str(team.id)]})
    assert client.get(f"/api/classes/{a}").json()["teams"] == []
    assert len(client.get(f"/api/classes/{b}").json()["teams"]) == 1

    # A teacher who doesn't run B can't take it away from B.
    auth_as(other_teacher)
    c = client.post("/api/classes", json={"name": "C"}).json()["id"]
    assert client.put(f"/api/classes/{c}/teams", json={"team_ids": [str(team.id)]}).status_code == 409

    # Deleting a class keeps its teams (they just leave the class).
    auth_as(teacher)
    assert client.delete(f"/api/classes/{b}").status_code == 204
    db.refresh(team)
    assert team.class_id is None


def test_super_admin_runs_any_class(client, db, auth_as):
    org, teacher, other_teacher, s1, s2 = _setup(db)
    boss = make_user(db, RoleType.super_admin, None)
    db.commit()
    auth_as(teacher)
    cid = client.post("/api/classes", json={"name": "Boss test"}).json()["id"]

    auth_as(boss)
    assert client.get(f"/api/classes/{cid}").json()["can_manage"] is True
    # The super admin may leave the instructor list empty.
    assert client.put(f"/api/classes/{cid}/members", json={"students": [], "instructors": []}).status_code == 200
    # And makes classes for a chosen school without becoming their instructor.
    res = client.post("/api/classes", json={"name": "Made by boss", "org_id": str(org.id)})
    assert res.status_code == 201 and res.json()["instructors"] == []


def test_roster_class_column(client, db, auth_as):
    org, teacher, other_teacher, s1, s2 = _setup(db)
    admin = make_user(db, RoleType.admin, org)
    db.commit()

    auth_as(teacher)
    cid = client.post("/api/classes", json={"name": "Period 3"}).json()["id"]
    # The org admin imports the roster but doesn't run Period 3; add them.
    client.put(f"/api/classes/{cid}/members", json={
        "students": [], "instructors": [str(teacher.id), str(admin.id)],
    })

    auth_as(admin)
    csv = (
        "alias,team,class\n"
        "zz-wolf1,zz-pack,Period 3\n"
        "zz-wolf2,zz-pack,period 3\n"
        f"{s1.username},,Period 3\n"
        "zz-wolf3,,Period 9\n"
    )
    out = client.post("/api/users/roster", json={"csv": csv}).json()
    results = {r["alias"]: r for r in out["rows"]}
    assert results["zz-wolf3"]["result"] == "error" and "Period 9" in results["zz-wolf3"]["message"]

    csv = "\n".join(csv.splitlines()[:-1]) + "\n"
    out = client.post("/api/users/roster", json={"csv": csv, "apply": True}).json()
    assert out["applied"] is True, out

    auth_as(teacher)
    klass = client.get(f"/api/classes/{cid}").json()
    assert {p["username"] for p in klass["students"]} == {"zz-wolf1", "zz-wolf2", s1.username}
    assert [t["name"] for t in klass["teams"]] == ["zz-pack"]


def test_a_teams_players_join_its_class(client, db, auth_as):
    from app.models import TeamMember

    org, teacher, other_teacher, s1, s2 = _setup(db)
    team = make_team(db, org)
    db.add(TeamMember(team_id=team.id, user_id=s1.id))
    db.add(TeamMember(team_id=team.id, user_id=other_teacher.id))  # a coach, not a student
    db.commit()

    auth_as(teacher)
    a = client.post("/api/classes", json={"name": "A"}).json()["id"]
    got = client.put(f"/api/classes/{a}/teams", json={"team_ids": [str(team.id)]}).json()
    assert [p["id"] for p in got["students"]] == [str(s1.id)]
    assert [p["id"] for p in got["instructor_people"]] == [str(teacher.id)]

    # Saving the same teams again adds nobody twice.
    got = client.put(f"/api/classes/{a}/teams", json={"team_ids": [str(team.id)]}).json()
    assert len(got["students"]) == 1

    # A player who joins the team later joins the class too.
    assert client.post(f"/api/teams/{team.id}/members", json={"user_id": str(s2.id)}).status_code in (200, 201)
    students = {p["id"] for p in client.get(f"/api/classes/{a}").json()["students"]}
    assert students == {str(s1.id), str(s2.id)}

    # Taking the team out of the class keeps its players as students.
    got = client.put(f"/api/classes/{a}/teams", json={"team_ids": []}).json()
    assert got["teams"] == [] and len(got["students"]) == 2


def test_roster_players_on_a_class_team_join_the_class(client, db, auth_as):
    org, teacher, other_teacher, s1, s2 = _setup(db)
    admin = make_user(db, RoleType.admin, org)
    team = make_team(db, org, name="zz-den")
    db.commit()

    auth_as(admin)
    cid = client.post("/api/classes", json={"name": "Period 5"}).json()["id"]
    client.put(f"/api/classes/{cid}/teams", json={"team_ids": [str(team.id)]})

    # No class column: the team's class is enough.
    out = client.post("/api/users/roster", json={"csv": "alias,team\nzz-cub1,zz-den\n", "apply": True}).json()
    assert out["applied"] is True, out
    klass = client.get(f"/api/classes/{cid}").json()
    assert [p["username"] for p in klass["students"]] == ["zz-cub1"]
