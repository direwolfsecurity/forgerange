"""Admin -> Proxmox -> Team servers: which login the check uses, and what is kept."""

from uuid import uuid4

import pytest

from app.core.security import get_current_user, hash_password
from app.main import app
from app.models import ProxmoxNode, Team, TeamMember, User
from app.models.admin_event import AdminEvent
from app.models.enums import RoleType
from app.models.range_asset import RangeAsset
from app.models.team_asset import TeamAsset
from app.routes import team_proxmox
from app.services.practice.server_setup import ProxmoxRootApi
from runtime.proxmox_client import ProxmoxAuthFailed, ProxmoxClient, ProxmoxUnreachable

from .helpers import FakeServer

FP = ":".join(["AA"] * 32)
PASSWORD = "typed-once-not-real"
ADDRESS = "192.0.2.5"
# Made-up endings, so a database that already has an "ana" doesn't clash.
STUDENTS = [f"ana-{uuid4().hex[:6]}", f"ben-{uuid4().hex[:6]}"]


@pytest.fixture
def user(db):
    admin = User(username=f"boss{uuid4().hex[:6]}", password_hash=hash_password("pw-not-used-12"),
                 role=RoleType.super_admin, platform_roles=["super_admin"])
    db.add(admin)
    db.flush()
    app.dependency_overrides[get_current_user] = lambda: admin
    return admin


@pytest.fixture
def server(db, user, monkeypatch):
    """A team with two students and a teacher on it, and its Proxmox server."""
    team = Team(name=f"Team {uuid4().hex[:6]}")
    asset = RangeAsset(name=f"pve-{uuid4().hex[:6]}", kind="hypervisor", zone="seat", mgmt_address=ADDRESS)
    people = [User(username=n, password_hash=hash_password("pw-not-used-12"), role=r, platform_roles=[r.value])
              for n, r in ((STUDENTS[0], RoleType.player), (STUDENTS[1], RoleType.player),
                          (f"teach-{uuid4().hex[:6]}", RoleType.instructor))]
    db.add_all([team, asset, *people])
    db.flush()
    db.add(TeamAsset(asset_id=asset.id, team_id=team.id))
    db.add_all(TeamMember(team_id=team.id, user_id=p.id) for p in people)
    db.flush()
    monkeypatch.setattr(team_proxmox, "presented_fingerprint", lambda host: FP)
    return asset


def save_login(db):
    node = ProxmoxNode(name="saved", ip_address=ADDRESS, api_url=f"https://{ADDRESS}:8006/api2/json",
                       username="forgerange@pve!t", password_encrypted="x")
    db.add(node)
    db.flush()


def url(asset):
    return f"/api/team-proxmox/servers/{asset.id}/check"


def typed(**extra):
    return {"username": "root@pam", "password": PASSWORD, "fingerprint": FP, **extra}


def test_lists_team_and_seat_servers(client, db, server):
    spare = RangeAsset(name=f"spare-{uuid4().hex[:6]}", kind="hypervisor", zone="seat")
    core = RangeAsset(name=f"core-{uuid4().hex[:6]}", kind="hypervisor", zone="grey", mgmt_address="10.0.0.9")
    db.add_all([spare, core])
    db.flush()
    save_login(db)
    rows = {r["name"]: r for r in client.get("/api/team-proxmox/servers").json()}
    assert rows[server.name]["address"] == ADDRESS
    assert rows[server.name]["saved_login"] == "forgerange@pve!t"
    assert rows[server.name]["team_name"].startswith("Team ")
    assert rows[spare.name]["team_name"] is None and rows[spare.name]["address"] is None
    assert core.name not in rows
    assert client.post(url(spare), json={}).status_code == 422
    assert client.post(url(core), json={}).status_code == 404


def test_without_a_saved_login_it_asks(client, server):
    r = client.post(url(server), json={})
    assert r.status_code == 200 and r.json()["status"] == "needs_login"


def test_the_saved_login_is_used_first(client, db, server, monkeypatch):
    save_login(db)
    fake = FakeServer(STUDENTS)
    monkeypatch.setattr(team_proxmox, "saved_api", lambda node_id: fake)
    body = client.post(url(server), json={}).json()
    assert body["status"] == "done"
    assert body["report"]["locked"] is True, body["report"]["findings"]    # the teacher needs no account
    assert body["report"]["login"] == "forgerange@pve!t"


def test_a_saved_login_that_sees_too_little_asks_for_root(client, db, server, monkeypatch):
    save_login(db)
    fake = FakeServer(STUDENTS)
    fake.login_privs.pop("Sys.Audit")
    monkeypatch.setattr(team_proxmox, "saved_api", lambda node_id: fake)
    body = client.post(url(server), json={}).json()
    assert body["status"] == "needs_login" and "Sys.Audit" in body["reason"]


@pytest.mark.parametrize("error, status", [(ProxmoxAuthFailed("no"), 200), (ProxmoxUnreachable("gone"), 502)])
def test_saved_login_refused_or_server_gone(client, db, server, monkeypatch, error, status):
    save_login(db)

    def fail(node_id):
        raise error
    monkeypatch.setattr(team_proxmox, "saved_api", fail)
    assert client.post(url(server), json={}).status_code == status


def test_a_typed_password_is_used_once_and_kept_nowhere(client, db, server, monkeypatch):
    seen = []

    def login(host, fingerprint, username, password):
        seen.append((host, fingerprint, username, password))
        return FakeServer(STUDENTS)
    monkeypatch.setattr(team_proxmox, "typed_api", login)
    r = client.post(url(server), json=typed())
    assert r.json()["status"] == "done"
    assert seen == [(ADDRESS, FP, "root@pam", PASSWORD)]
    assert PASSWORD not in r.text
    assert db.query(ProxmoxNode).filter(ProxmoxNode.ip_address == ADDRESS).count() == 0
    line = db.query(AdminEvent).filter(AdminEvent.kind == "server.check", AdminEvent.server == server.name).one()
    assert "nothing changed" in line.detail and PASSWORD not in line.detail


def test_a_changed_certificate_stops_before_the_password_is_sent(client, server, monkeypatch):
    monkeypatch.setattr(team_proxmox, "typed_api", lambda *a: pytest.fail("password sent"))
    assert client.post(url(server), json=typed(fingerprint=":".join(["BB"] * 32))).status_code == 409


def test_platform_admin_only(client, db, server, user):
    user.role = RoleType.instructor
    user.platform_roles = ["instructor"]
    assert client.get("/api/team-proxmox/servers").status_code == 403
    assert client.post(url(server), json={}).status_code == 403


@pytest.mark.parametrize("cls, method", [(ProxmoxRootApi, "get"), (ProxmoxClient, "api_get")])
def test_the_real_clients_take_proxmoxs_own_path_option(cls, method, monkeypatch):
    """access/permissions has an option called path, like the client's first argument."""
    from types import SimpleNamespace
    sent = {}

    def send(self, verb, url, **kwargs):
        sent.update(kwargs, verb=verb)
        return SimpleNamespace(status_code=200, text="", json=lambda: {"data": {"/": {}}})
    api = cls.__new__(cls)
    api.base, api.auth = "https://x", SimpleNamespace(base_api_url="https://x")
    monkeypatch.setattr(cls, "_send", send)
    monkeypatch.setattr(cls, "_headers", lambda self, **k: {}, raising=False)
    getattr(api, method)("access/permissions", path="/access")
    assert sent["verb"] == "GET" and sent["params"] == {"path": "/access"}


def test_the_check_is_handed_reads_only():
    api = team_proxmox.ReadOnly(lambda path, /, **params: None)
    assert not any(hasattr(api, name) for name in ("post", "put", "delete"))
