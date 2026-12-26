"""Open as instructor: a teacher in a team's Proxmox server, and the pool students can't see."""

import pytest
from jose import jwt
from urllib.parse import urlsplit

from app.models import User
from app.models.admin_event import AdminEvent
from app.models.enums import RoleType
from app.models.organization import Organization
from app.models.team_asset import TeamAsset
from app.models import Team
from app.routes import proxmox_signin as routes
from app.services import login_guard
from app.services.lockdown import target
from app.services.lockdown.apply import make_plan, may_run, run_plan

from .test_one_login import authorize, fake, get_code, log_in, look, signin, swap, turn_on  # noqa: F401
from .test_routes import STUDENTS, server, user  # noqa: F401 (fixtures)

PASSWORD = "pw-not-used-12"            # what the shared fixtures give everyone
STAFF = "instructors-forgerange"


@pytest.fixture(autouse=True)
def ready(monkeypatch):
    monkeypatch.setattr(login_guard, "guesses", login_guard.Guesses())
    monkeypatch.setattr(routes, "groups_there", lambda address, db: {STAFF})
    monkeypatch.setattr(routes, "ask_proxmox", lambda row: f"{row.issuer}/authorize?x=1")


def ask_in(client, row, password=PASSWORD):
    return client.post(f"/api/proxmox-signin/instructor/{row.asset_id}", json={"password": password})


def groups_in(client, row, answer):
    keys = client.get(urlsplit(row.issuer).path + "/keys").json()
    return jwt.decode(answer.json()["id_token"], keys, algorithms=["RS256"], audience=row.client_id,
                      issuer=row.issuer)["groups"]


def lines(db, row_server):
    return db.query(AdminEvent).filter(AdminEvent.kind == "server.open_as_instructor",
                                       AdminEvent.server == row_server.name).all()


def test_an_admin_gets_in_after_typing_the_password(client, db, signin, server, user):  # noqa: F811
    log_in(client, db, user.username)
    assert authorize(client, signin).status_code == 403          # being logged in is not enough
    assert ask_in(client, signin, "wrong").status_code == 400
    assert not lines(db, server)
    opened = ask_in(client, signin)
    assert opened.status_code == 200 and opened.json()["url"].startswith(signin.issuer)
    cookie = opened.headers["set-cookie"].lower()
    assert "httponly" in cookie and "path=/api/proxmox-signin" in cookie and "max-age=120" in cookie
    assert groups_in(client, signin, swap(client, signin, get_code(client, signin))) == ["instructors"]
    assert authorize(client, signin).status_code == 403          # once per password
    (line,) = lines(db, server)
    assert line.ok and line.actor_id == user.id


def test_the_note_is_no_session_and_only_fits_one_person_and_server(client, db, signin, user):  # noqa: F811
    log_in(client, db, user.username)
    ask_in(client, signin)
    note = client.cookies.get("proxmox_staff")
    teacher = next(u for u in db.query(User).filter(User.username.like("teach-%")).order_by(User.created_at.desc()))
    assert not routes.svc.pass_is_good(signin, teacher, note)
    client.cookies.clear()
    client.cookies.set("session", note)
    assert client.get("/api/me").status_code == 401


def test_students_cannot_and_their_own_way_in_is_unchanged(client, db, signin):  # noqa: F811
    log_in(client, db, STUDENTS[0])
    assert ask_in(client, signin).status_code == 403
    assert groups_in(client, signin, swap(client, signin, get_code(client, signin))) == ["students"]


def test_a_teacher_only_gets_in_to_servers_of_their_own_teams(client, db, signin, server):  # noqa: F811
    teacher = db.query(User).filter(User.username.like("teach-%")).order_by(User.created_at.desc()).first()
    assert teacher.role == RoleType.instructor
    orgs = [Organization(name=f"{n}-{server.name}") for n in ("ours", "theirs")]
    db.add_all(orgs)
    db.flush()
    team = db.query(Team).join(TeamAsset, TeamAsset.team_id == Team.id).filter(TeamAsset.asset_id == server.id).one()
    teacher.org_id, team.org_id = orgs[0].id, orgs[1].id
    db.flush()
    log_in(client, db, teacher.username)
    assert ask_in(client, signin).status_code == 403
    team.org_id = orgs[0].id
    db.flush()
    assert ask_in(client, signin).status_code == 200


def test_it_says_when_lockdown_has_to_run_first(client, db, signin, server, user, monkeypatch):  # noqa: F811
    monkeypatch.setattr(routes, "groups_there", lambda address, db: {"students-forgerange"})
    log_in(client, db, user.username)
    answer = ask_in(client, signin)
    assert answer.status_code == 409 and "Lock down once more" in answer.json()["detail"]


# ------------------------------------------------------------------ what lockdown sets up

def locked(client, server, fake):  # noqa: F811
    turn_on(client, server)
    assert not run_plan(fake, make_plan(look(fake)), "pve-a").failed
    assert look(fake).report.locked and not make_plan(look(fake)).steps


def test_lockdown_gives_teachers_every_vm_and_no_server_settings(client, server, fake):  # noqa: F811
    locked(client, server, fake)
    given = {a["path"]: a["roleid"] for a in fake.acl if a["ugid"] == STAFF}
    assert given == target.staff_grants() and given["/vms"] == "PVEVMAdmin"
    assert not {"Administrator", "PVEAdmin", "PVESysAdmin", "PVEUserAdmin", "PVEDatastoreAdmin"} & set(given.values())


def test_a_teachers_account_is_left_alone_but_cannot_lock_down(client, server, fake):  # noqa: F811
    locked(client, server, fake)
    fake.users["tim@forgerange"] = {"enable": 1, "groups": STAFF}
    fake.users["sneaky@pve"] = {"enable": 1, "groups": STAFF}      # not made by ForgeRange's sign-in
    seen = look(fake)
    kinds = {a["userid"]: a["kind"] for a in seen.report.accounts}
    assert kinds["tim@forgerange"] == "helper" and kinds["sneaky@pve"] == "other"
    assert not may_run(seen, "tim@forgerange")
    run_plan(fake, make_plan(seen), "pve-a")
    assert fake.users["tim@forgerange"]["enable"] == 1 and fake.users["sneaky@pve"]["enable"] == 0


def test_a_student_in_the_teachers_group_is_taken_out(client, server, fake):  # noqa: F811
    locked(client, server, fake)
    who = f"{STUDENTS[0]}@forgerange"
    fake.users[who] = {"enable": 1, "groups": f"students-forgerange,{STAFF}"}
    assert not look(fake).report.locked
    run_plan(fake, make_plan(look(fake)), "pve-a")
    assert fake.users[who]["groups"] == "students-forgerange"


def test_lockdown_leaves_the_range_pool_hidden(client, server, fake):  # noqa: F811
    fake.guests[900] = ({"type": "qemu", "name": "scorer", "pool": "range"}, {"net0": "virtio=A,bridge=vmbr0"})
    fake.pools.append("range") if "range" not in fake.pools else None
    locked(client, server, fake)
    assert fake.guests[900][0]["pool"] == "range"
    assert not any(a["path"] in ("/pool/range", "/vms", "/") for a in fake.acl if a["ugid"].startswith("students"))
