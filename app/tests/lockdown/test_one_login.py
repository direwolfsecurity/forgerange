"""One login: students get in to their team's Proxmox server through ForgeRange."""

import base64
import hashlib
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

import pytest
from jose import jwt

from app.core.security import create_access_token, get_current_user, hash_password
from app.main import app
from app.models import User
from app.models.admin_event import AdminEvent
from app.models.enums import RoleType
from app.models.proxmox_signin import ProxmoxSignin, ProxmoxSigninCode
from app.routes import proxmox_signin as routes
from app.routes import team_proxmox
from app.services.lockdown import target
from app.services.lockdown.apply import make_plan, run_plan
from app.services.lockdown.inspect import inspect_server

from .helpers import ChangingServer
from .test_routes import ADDRESS, FP, PASSWORD, STUDENTS, server, typed, user  # noqa: F401 (fixtures)

SITE = "https://range.example"
ORIGIN = f"https://{ADDRESS}:8006"
VERIFIER = "v" * 50
CHALLENGE = base64.urlsafe_b64encode(hashlib.sha256(VERIFIER.encode()).digest()).rstrip(b"=").decode()


@pytest.fixture
def fake(monkeypatch):
    fake = ChangingServer(students=STUDENTS)
    monkeypatch.setattr(team_proxmox, "typed_write_api", lambda *a: fake)
    return fake


def turn_on(client, server, **extra):  # noqa: F811
    return client.post(f"/api/team-proxmox/servers/{server.id}/one-login", json=typed(site=SITE, **extra))


@pytest.fixture
def signin(client, db, server, fake):  # noqa: F811
    assert turn_on(client, server).json() == {"on": True, "error": "", "command": ""}
    app.dependency_overrides.pop(get_current_user)
    row = db.get(ProxmoxSignin, server.id)
    row.secret = fake.realms["forgerange"]["client-key"]
    return row


def log_in(client, db, name):
    who = db.query(User).filter(User.username == name).one()
    client.cookies.set("session", create_access_token({"sub": str(who.id)}))
    return who


def path(row, end):
    return urlsplit(row.issuer).path + end


def ask(row, **changes):
    params = {"response_type": "code", "client_id": row.client_id, "redirect_uri": ORIGIN, "state": "st", "nonce": "no",
              "code_challenge": CHALLENGE, "code_challenge_method": "S256", "scope": "openid profile", **changes}
    return {k: v for k, v in params.items() if v is not None}


def authorize(client, row, **changes):
    return client.get(path(row, "/authorize"), params=ask(row, **changes), follow_redirects=False)


def swap(client, row, code, secret=None, **changes):
    form = {"grant_type": "authorization_code", "code": code, "redirect_uri": ORIGIN, "code_verifier": VERIFIER,
            **changes}
    return client.post(path(row, "/token"), data=form, auth=(row.client_id, secret or row.secret))


def get_code(client, row):
    back = authorize(client, row)
    assert back.status_code == 302 and back.headers["location"].startswith(f"{ORIGIN}?")
    query = parse_qs(urlsplit(back.headers["location"]).query)
    assert query["state"] == ["st"]
    return query["code"][0]


# ------------------------------------------------------------------ turning it on and off

def test_turning_it_on_sets_up_the_realm_and_tests_it(client, db, server, fake):  # noqa: F811
    assert turn_on(client, server).json()["on"] is True
    row, realm = db.get(ProxmoxSignin, server.id), fake.realms["forgerange"]
    assert realm["type"] == "openid" and realm["issuer-url"] == row.issuer and row.issuer.startswith(SITE)
    assert realm["username-claim"] == "preferred_username" and realm["autocreate"] == 1 and realm["groups-claim"] == "groups"
    assert realm["client-key"] not in (row.secret_hash, row.signing_key_encrypted)
    assert "PRIVATE KEY" not in row.signing_key_encrypted
    listed = {r["name"]: r for r in client.get("/api/team-proxmox/servers").json()}
    assert listed[server.name]["one_login"] is True
    for line in db.query(AdminEvent).filter(AdminEvent.server == server.name):
        assert PASSWORD not in (line.detail or "") and realm["client-key"] not in (line.detail or "")

    old = row.client_id
    assert turn_on(client, server).json()["on"] is True          # again: new secret, same realm
    assert fake.realms["forgerange"]["client-id"] != old


def test_a_failed_test_leaves_it_off_and_says_how_to_trust_the_range(client, db, server, fake, monkeypatch):  # noqa: F811
    def refuse(data):
        raise RuntimeError("certificate verify failed")
    monkeypatch.setattr(fake, "auth_url", refuse)
    answer = turn_on(client, server).json()
    assert answer["on"] is False and "certificate verify failed" in answer["error"]
    assert "http://range.example/trust/root_ca.crt" in answer["command"]
    assert "forgerange" not in fake.realms and db.get(ProxmoxSignin, server.id) is None


@pytest.mark.parametrize("site", ["http://range.example", "https://range.example/x", "https://a@b", "", "https://"])
def test_it_needs_an_https_address(client, server, fake, site):  # noqa: F811
    assert client.post(f"/api/team-proxmox/servers/{server.id}/one-login",
                       json=typed(site=site)).status_code == 422
    assert not fake.changes


def test_a_students_own_login_cannot_turn_it_on(client, server, fake):  # noqa: F811
    assert turn_on(client, server, username=f"{STUDENTS[0]}@pve").status_code == 422
    assert not fake.changes


def test_turning_it_off_removes_the_realm(client, db, server, fake):  # noqa: F811
    turn_on(client, server)
    off = client.post(f"/api/team-proxmox/servers/{server.id}/one-login/off", json=typed())
    assert off.json()["on"] is False
    assert "forgerange" not in fake.realms and db.get(ProxmoxSignin, server.id) is None


# ------------------------------------------------------------------ signing in

def test_a_student_on_the_team_gets_in_as_themselves(client, db, signin):
    who = log_in(client, db, STUDENTS[0])
    details = client.get(path(signin, "/.well-known/openid-configuration")).json()
    assert details["issuer"] == signin.issuer
    keys = client.get(urlsplit(details["jwks_uri"]).path).json()
    answer = swap(client, signin, get_code(client, signin))
    assert answer.status_code == 200 and answer.headers["cache-control"] == "no-store"
    note = jwt.decode(answer.json()["id_token"], keys, algorithms=["RS256"], audience=signin.client_id,
                      issuer=signin.issuer)
    assert note["preferred_username"] == STUDENTS[0] and note["sub"] == str(who.id) and note["nonce"] == "no"
    assert note["groups"] == ["students"]


def test_a_code_works_once(client, db, signin):
    log_in(client, db, STUDENTS[0])
    code = get_code(client, signin)
    assert swap(client, signin, code).status_code == 200
    assert swap(client, signin, code).json() == {"error": "invalid_grant"}


def test_a_wrong_try_uses_the_code_up(client, db, signin):
    log_in(client, db, STUDENTS[0])
    code = get_code(client, signin)
    assert swap(client, signin, code, code_verifier="w" * 50).status_code == 400
    assert swap(client, signin, code).status_code == 400


def test_an_old_code_is_refused(client, db, signin):
    log_in(client, db, STUDENTS[0])
    code = get_code(client, signin)
    db.query(ProxmoxSigninCode).update({"expires_at": datetime.now(timezone.utc) - timedelta(seconds=1)})
    assert swap(client, signin, code).status_code == 400


def test_only_the_server_can_swap_a_code(client, db, signin):
    log_in(client, db, STUDENTS[0])
    code = get_code(client, signin)
    assert swap(client, signin, code, secret="guess").status_code == 401
    assert client.post(path(signin, "/token"), data={"code": code}).status_code == 401
    assert swap(client, signin, code).status_code == 200


def test_a_student_moved_off_the_team_is_refused_at_the_swap(client, db, signin, monkeypatch):
    log_in(client, db, STUDENTS[0])
    code = get_code(client, signin)
    monkeypatch.setattr(routes.svc, "may_sign_in", lambda *a: False)
    assert swap(client, signin, code).status_code == 400


def test_other_people_are_turned_away(client, db, signin):
    outsider = User(username=f"cat-{uuid4().hex[:6]}", password_hash=hash_password("pw-not-used-12"),
                    role=RoleType.player, platform_roles=["player"])
    db.add(outsider)
    db.flush()
    log_in(client, db, outsider.username)
    assert authorize(client, signin).status_code == 403
    teacher = db.query(User).filter(User.username.like("teach-%"), User.role == RoleType.instructor).first()
    log_in(client, db, teacher.username)
    assert authorize(client, signin).status_code == 403


@pytest.mark.parametrize("changes", [
    {"redirect_uri": "https://evil.example"}, {"redirect_uri": f"{ORIGIN}.evil.example"}, {"client_id": "x"},
    {"code_challenge": None}, {"code_challenge_method": "plain"}, {"nonce": None}, {"response_type": "token"}])
def test_a_wrong_request_never_sends_the_browser_anywhere(client, db, signin, changes):
    log_in(client, db, STUDENTS[0])
    back = authorize(client, signin, **changes)
    assert back.status_code == 400 and "location" not in back.headers


def test_not_logged_in_goes_to_login_and_back(client, signin):
    back = authorize(client, signin)
    where = urlsplit(back.headers["location"])
    assert back.status_code == 302 and where.path == "/login" and not where.netloc
    assert parse_qs(where.query)["next"][0].startswith(path(signin, "/authorize?"))


# ------------------------------------------------------------------ the link in ForgeRange

def open_link(client, row):
    return client.get(f"/api/proxmox-signin/open/{row.asset_id}", follow_redirects=False).headers["location"]


def test_the_link_starts_the_sign_in(client, db, signin, monkeypatch):
    log_in(client, db, STUDENTS[0])
    url = f"{signin.issuer}/authorize?state=1"
    monkeypatch.setattr(routes, "ask_proxmox", lambda row: url)
    assert open_link(client, signin) == url
    monkeypatch.setattr(routes, "ask_proxmox", lambda row: "https://evil.example/authorize?")
    assert open_link(client, signin) == ORIGIN


def test_the_link_falls_back_to_the_proxmox_page(client, db, signin, monkeypatch):
    def down(row):
        raise OSError("no route")
    monkeypatch.setattr(routes, "ask_proxmox", down)
    log_in(client, db, STUDENTS[0])
    assert open_link(client, signin) == ORIGIN


# ------------------------------------------------------------------ lockdown with one login on

def look(fake, team=STUDENTS):
    return inspect_server(fake, team_users=team, login="root@pam")


def test_new_accounts_are_made_at_the_first_sign_in(client, db, server, fake):  # noqa: F811
    turn_on(client, server)
    assert any("old account" in f.text for f in look(fake).report.findings)
    result = run_plan(fake, make_plan(look(fake)), "pve-a")
    assert not result.failed and not result.passwords
    assert not any(u.endswith("@forgerange") for u in fake.users)
    assert {a["path"] for a in fake.acl if a["ugid"] == "students-forgerange"} == set(target.grants())
    assert not [a for a in fake.acl if a["ugid"] == "students"]
    for name in STUDENTS:
        assert fake.users[f"{name}@pve"]["enable"] == 0
    assert look(fake).report.locked and not make_plan(look(fake)).steps

    # Someone signs in, and someone else joins the team: nothing to run again.
    fake.users[f"{STUDENTS[0]}@forgerange"] = {"enable": 1, "groups": "students-forgerange"}
    seen = look(fake, [*STUDENTS, "newcomer"])
    assert seen.report.locked and not make_plan(seen).steps


def test_a_server_locked_down_before_this_is_moved_over(fake):
    """Its realm makes no accounts, and its students are in the old group."""
    fake.realms["forgerange"] = {"type": "openid", "autocreate": 0}
    fake.users = {"root@pam": {"enable": 1}, "instructor@pve": {"enable": 1},
                  **{f"{n}@forgerange": {"enable": 1, "groups": "students"} for n in STUDENTS}}
    assert not look(fake).report.locked
    result = run_plan(fake, make_plan(look(fake)), "pve-a")
    assert not result.failed and not result.passwords
    assert fake.realms["forgerange"] == {"type": "openid", **target.SELF_MADE_ACCOUNTS}
    for name in STUDENTS:
        assert fake.users[f"{name}@forgerange"] == {"enable": 1, "groups": "students-forgerange"}
    assert look(fake).report.locked and not make_plan(look(fake)).steps


def test_a_student_who_left_the_team_is_turned_off(fake):
    fake.realms["forgerange"] = {"type": "openid", **target.SELF_MADE_ACCOUNTS}
    run_plan(fake, make_plan(look(fake)), "pve-a")
    fake.users["gone@forgerange"] = {"enable": 1, "groups": "students-forgerange"}
    run_plan(fake, make_plan(look(fake)), "pve-a")
    assert fake.users["gone@forgerange"]["enable"] == 0


def test_an_older_proxmox_still_gets_its_accounts_from_lockdown(client, server, fake):  # noqa: F811
    fake.version = "8.3.5"
    turn_on(client, server)
    assert fake.realms["forgerange"]["autocreate"] == 0 and "groups-claim" not in fake.realms["forgerange"]
    result = run_plan(fake, make_plan(look(fake)), "pve-a")
    assert not result.failed and not result.passwords
    for name in STUDENTS:
        assert fake.users[f"{name}@forgerange"]["groups"] == "students"
        assert fake.users[f"{name}@pve"]["enable"] == 0
    assert look(fake).report.locked and not make_plan(look(fake)).steps


@pytest.mark.parametrize("version,can", [("8.4.0", True), ("9.0.3", True), ("10.0", True), ("8.3.7", False), ("", False),
                                         ("9.0.0~11", True)])
def test_which_proxmox_versions_can_make_accounts(version, can):
    assert target.takes_self_made(version) is can
