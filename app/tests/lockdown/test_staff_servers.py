"""One login for the range's own servers: practice, grey, red and the backup server."""

from uuid import uuid4

import pytest

from app.core.security import get_current_user, hash_password
from app.main import app
from app.models import ProxmoxNode, User
from app.models.enums import RoleType
from app.models.practice import PracticeBackupServer
from app.models.proxmox_signin import ProxmoxSignin
from app.models.range_asset import RangeAsset
from app.routes import practice_servers
from app.routes import proxmox_signin as routes
from app.services import login_guard
from app.services.lockdown import target

from . import test_one_login as one
from .helpers import ChangingServer
from .test_routes import ADDRESS, FP, STUDENTS, server, typed, user  # noqa: F401 (fixtures)

GREY, PBS = "192.0.2.9", "192.0.2.7"
STAFF = target.STAFF_SIGNIN_GROUP
PASSWORD = "pw-not-used-12"


class Pbs:
    """A pretend backup server's sign-in settings."""

    def __init__(self):
        self.realms, self.users, self.acl = {}, {"root@pam"}, set()

    def get(self, path, **params):
        return {"config/access/openid": list(self.realms.values()), "access/users": [{"userid": u} for u in self.users]}[path]

    def post(self, path, data=None):
        if path == "config/access/openid":
            assert data["realm"] not in self.realms
            self.realms[data["realm"]] = data
        elif path == "access/users":
            assert data["userid"] not in self.users and "password" not in data
            self.users.add(data["userid"])
        else:
            assert path == "access/openid/auth-url"
            return f"{self.realms[data['realm']]['issuer-url']}/authorize?x=1"

    def put(self, path, data=None):
        assert path == "access/acl" and data["auth-id"] in self.users
        self.acl.add((data["path"], data["role"], data["auth-id"]))

    def delete(self, path, **params):
        del self.realms[path.rsplit("/", 1)[1]]


@pytest.fixture
def grey(db, user, monkeypatch):  # noqa: F811
    db.query(PracticeBackupServer).delete()
    node = ProxmoxNode(name=f"grey-{uuid4().hex[:6]}", ip_address=GREY, api_url=f"https://{GREY}:8006/api2/json",
                       username="root@pam", password_encrypted="x", role="infrastructure")
    db.add(node)
    db.flush()
    node.fake = ChangingServer(students=())
    monkeypatch.setattr(practice_servers, "presented_fingerprint", lambda host, port: FP)
    monkeypatch.setattr(practice_servers, "make_root_api", lambda *a: node.fake)
    monkeypatch.setattr(login_guard, "guesses", login_guard.Guesses())
    monkeypatch.setattr(routes, "ask_proxmox", lambda row: f"{row.issuer}/authorize?x=1")
    return node


@pytest.fixture
def pbs(db, grey, monkeypatch):
    fake = Pbs()
    db.add(PracticeBackupServer(server=PBS, port=8007, datastore="store1", username="forgerange@pbs!practice",
                                secret_encrypted="x", fingerprint=FP))
    db.flush()
    monkeypatch.setattr(practice_servers, "make_pbs_api", lambda *a: fake)
    return fake


def turn(client, server_id, end="", **extra):
    return client.post(f"/api/staff-servers/{server_id}/one-login{end}", json=typed(site=one.SITE, **extra))


def listed(client):
    return {r["id"]: r for r in client.get("/api/staff-servers").json()}


def open_it(client, asset_id):
    return client.post(f"/api/proxmox-signin/instructor/{asset_id}", json={"password": PASSWORD})


def test_a_grey_server_gives_admins_every_vm_and_nothing_else(client, db, grey, user):  # noqa: F811
    before = dict(grey.fake.users)
    assert listed(client)[str(grey.id)]["one_login"] is False
    assert turn(client, grey.id).json() == {"on": True, "error": "", "command": ""}
    given = {a["path"]: a["roleid"] for a in grey.fake.acl if a["ugid"] == STAFF}
    assert given == target.STAFF_SERVER_GRANTS
    assert not {"Administrator", "PVEAdmin", "PVESysAdmin", "PVEUserAdmin", "PVEDatastoreAdmin"} & set(given.values())
    assert grey.fake.realms["forgerange"]["default"] == 0 and grey.fake.users == before    # its own logins stay
    row = listed(client)[str(grey.id)]
    assert row["one_login"] is True
    app.dependency_overrides.pop(get_current_user)
    one.log_in(client, db, user.username)
    assert open_it(client, row["asset_id"]).status_code == 200


def test_nobody_but_a_platform_admin(client, db, server, grey, user):  # noqa: F811
    turn(client, grey.id)
    asset_id = listed(client)[str(grey.id)]["asset_id"]
    signin = db.get(ProxmoxSignin, asset_id)
    app.dependency_overrides.pop(get_current_user)
    teacher = db.query(User).filter(User.username.like("teach-%")).order_by(User.created_at.desc()).first()
    for name in (STUDENTS[0], teacher.username):
        one.log_in(client, db, name)
        assert client.get("/api/staff-servers").status_code == 403
        assert turn(client, grey.id).status_code == 403
        assert turn(client, grey.id, "/off").status_code == 403
        assert open_it(client, asset_id).status_code == 403
        assert one.authorize(client, signin, redirect_uri=signin.origin).status_code == 403


def test_a_teams_server_is_not_in_this_list(client, db, server, grey):  # noqa: F811
    node = ProxmoxNode(name="x", ip_address=ADDRESS, api_url="x", username="x", password_encrypted="x", role="red")
    db.add(node)
    db.flush()
    assert str(node.id) not in listed(client)
    assert turn(client, node.id).status_code == 404


def test_an_old_proxmox_is_refused(client, db, grey, monkeypatch):
    monkeypatch.setattr(target, "takes_self_made", lambda version: False)
    assert turn(client, grey.id).status_code == 422 and not grey.fake.changes


def test_when_the_server_does_not_trust_the_range(client, db, grey, monkeypatch):
    def refuse(data):
        raise RuntimeError("certificate verify failed")
    monkeypatch.setattr(grey.fake, "auth_url", refuse)
    answer = turn(client, grey.id).json()
    assert answer["on"] is False and "trust/root_ca.crt" in answer["command"]
    assert "forgerange" not in grey.fake.realms and listed(client)[str(grey.id)]["one_login"] is False


def test_another_certificate_stops_it(client, grey, monkeypatch):
    monkeypatch.setattr(practice_servers, "presented_fingerprint", lambda host, port: ":".join(["BB"] * 32))
    assert turn(client, grey.id).status_code == 409 and not grey.fake.changes


def test_the_backup_server_gets_an_account_for_each_admin(client, db, pbs, user):  # noqa: F811
    teacher = User(username=f"teach-{uuid4().hex[:6]}", password_hash=hash_password(PASSWORD),
                   role=RoleType.instructor, platform_roles=["instructor"])
    db.add(teacher)
    db.flush()
    assert turn(client, "backup").json()["on"] is True
    me = f"{user.username}@forgerange"
    assert {(p, r) for p, r, who in pbs.acl if who == me} == {("/", "Audit"), ("/datastore/store1", "DatastoreReader")}
    assert f"{teacher.username}@forgerange" not in pbs.users
    assert pbs.realms["forgerange"]["autocreate"] == 0
    row = db.get(ProxmoxSignin, listed(client)["backup"]["asset_id"])
    assert row.origin == f"https://{PBS}:8007"
    assert turn(client, "backup").json()["on"] is True                 # again: fine
    assert turn(client, "backup", "/off").json()["on"] is False
    assert not pbs.realms and listed(client)["backup"]["one_login"] is False


def test_a_backup_server_reached_by_name_shows_its_state(client, db, pbs):
    db.query(PracticeBackupServer).one().server = "pbs.example"
    db.flush()
    assert turn(client, "backup").json()["on"] is True
    assert listed(client)["backup"]["one_login"] is True


def test_a_backup_server_on_the_same_machine_does_not_take_over(client, db, grey, pbs):
    db.query(PracticeBackupServer).one().server = GREY
    db.flush()
    assert turn(client, grey.id).json()["on"] is True
    rows = listed(client)
    assert rows[str(grey.id)]["one_login"] is True and rows["backup"]["one_login"] is False
    assert turn(client, "backup").status_code == 409 and not pbs.realms
    assert listed(client)[str(grey.id)]["one_login"] is True


# ------------------------------------------------------------------ the question the backup server asks

fake, signin = one.fake, one.signin


def test_the_second_note_only_answers_who_it_is(client, db, signin):  # noqa: F811
    one.log_in(client, db, STUDENTS[0])
    answer = one.swap(client, signin, one.get_code(client, signin)).json()

    def ask(note):
        return client.get(one.path(signin, "/userinfo"), headers={"Authorization": f"Bearer {note}"})
    who = ask(answer["access_token"])
    assert who.status_code == 200 and who.json()["preferred_username"] == STUDENTS[0]
    assert set(who.json()) == {"sub", "preferred_username"}
    assert ask(answer["id_token"]).status_code == 401 and ask("junk").status_code == 401
    assert client.get(one.path(signin, "/userinfo")).status_code == 401
    client.cookies.clear()
    client.cookies.set("session", answer["access_token"])
    assert client.get("/api/me").status_code == 401
