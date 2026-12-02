# Roster import (aliases only) and the first-login password change.

from uuid import uuid4

from app.core.security import get_current_user
from app.main import app
from app.models import Team, User
from app.models.enums import RoleType

from .helpers import make_org, make_user


def _roster(tag):
    return (
        "alias,team,role\n"
        f"a{tag},Red {tag},\n"
        f"b{tag},Red {tag},player\n"
        f"c{tag},,observer\n"
    )


def _real_auth():
    """Use the real cookie login instead of the test override."""
    app.dependency_overrides.pop(get_current_user, None)


def test_preview_then_apply_gives_codes_once(client, db, auth_as):
    org = make_org(db)
    admin = make_user(db, RoleType.admin, org)
    db.commit()
    auth_as(admin)
    tag = uuid4().hex[:6]

    preview = client.post("/api/users/roster", json={"csv": _roster(tag)}).json()
    assert preview["applied"] is False
    assert [r["result"] for r in preview["rows"]] == ["new", "new", "new"]
    assert all(r["setup_code"] is None for r in preview["rows"])
    assert preview["teams_created"] == [f"Red {tag}"]
    assert db.query(User).filter(User.username == f"a{tag}").first() is None

    done = client.post("/api/users/roster", json={"csv": _roster(tag), "apply": True}).json()
    assert done["applied"] is True
    codes = {r["alias"]: r["setup_code"] for r in done["rows"]}
    assert all(codes.values())
    a = db.query(User).filter(User.username == f"a{tag}").one()
    assert a.must_change_password is True
    assert a.org_id == org.id
    team = db.query(Team).filter(Team.name == f"Red {tag}").one()
    assert team.org_id == org.id

    again = client.post("/api/users/roster", json={"csv": _roster(tag), "apply": True}).json()
    assert [r["result"] for r in again["rows"]] == ["exists", "exists", "exists"]
    assert all(r["setup_code"] is None for r in again["rows"])


def test_bad_rows_block_everything(client, db, auth_as):
    org = make_org(db)
    admin = make_user(db, RoleType.admin, org)
    db.commit()
    auth_as(admin)
    tag = uuid4().hex[:6]
    bad = _roster(tag) + "Has Spaces,,\n" + f"d{tag},,admin\n"
    out = client.post("/api/users/roster", json={"csv": bad, "apply": True}).json()
    assert out["applied"] is False
    assert [r["result"] for r in out["rows"]][-2:] == ["error", "error"]
    assert db.query(User).filter(User.username == f"a{tag}").first() is None


def test_name_columns_are_refused(client, db, auth_as):
    org = make_org(db)
    admin = make_user(db, RoleType.admin, org)
    db.commit()
    auth_as(admin)
    res = client.post("/api/users/roster", json={"csv": "alias,first,last\nx1,Jo,Smith\n"})
    assert res.status_code == 422
    assert "aliases only" in res.text


def test_instructors_cannot_import_a_roster(client, db, auth_as):
    org = make_org(db)
    teacher = make_user(db, RoleType.instructor, org)
    db.commit()
    auth_as(teacher)
    assert client.post("/api/users/roster", json={"csv": "alias\nzz1\n"}).status_code == 403


def test_first_login_must_set_a_password(client, db, auth_as):
    org = make_org(db)
    admin = make_user(db, RoleType.admin, org)
    db.commit()
    auth_as(admin)
    tag = uuid4().hex[:6]
    done = client.post("/api/users/roster", json={"csv": f"alias\np{tag}\n", "apply": True}).json()
    code = done["rows"][0]["setup_code"]

    _real_auth()
    client.cookies.clear()
    res = client.post("/api/login", json={"username": f"p{tag}", "password": code})
    assert res.status_code == 200
    me = client.get("/api/me").json()
    assert me["must_change_password"] is True

    # Everything else is refused until a password is chosen.
    assert client.get("/api/me/teams").status_code == 403
    assert client.get("/api/teams").status_code == 403

    bad = client.put("/api/me/password", json={"current_password": "wrong", "new_password": "long-enough-pw"})
    assert bad.status_code == 400
    ok = client.put("/api/me/password", json={"current_password": code, "new_password": "long-enough-pw"})
    assert ok.status_code == 204
    assert client.get("/api/me").json()["must_change_password"] is False
    assert client.get("/api/me/teams").status_code == 200

    client.cookies.clear()
    assert client.post("/api/login", json={"username": f"p{tag}", "password": code}).status_code == 401
    assert client.post("/api/login", json={"username": f"p{tag}", "password": "long-enough-pw"}).status_code == 200


def test_reset_setup_code(client, db, auth_as):
    org = make_org(db)
    admin = make_user(db, RoleType.admin, org)
    player = make_user(db, RoleType.player, org)
    other_admin = make_user(db, RoleType.admin, make_org(db))
    db.commit()

    auth_as(other_admin)
    assert client.post(f"/api/users/{player.id}/setup-code").status_code == 403

    auth_as(admin)
    res = client.post(f"/api/users/{player.id}/setup-code")
    assert res.status_code == 200
    assert len(res.json()["setup_code"]) == 14
    db.refresh(player)
    assert player.must_change_password is True
