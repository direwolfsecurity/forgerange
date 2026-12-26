"""Admin -> Proxmox -> Add server, for a team's server: look, add, start, then lock."""

from uuid import uuid4

import pytest

from app.core.security import fernet_decrypt
from app.models import ProxmoxNode, Team, TeamMember, User
from app.models.admin_event import AdminEvent
from app.models.range_asset import RangeAsset
from app.models.team_asset import TeamAsset
from app.routes import team_proxmox, team_server_setup
from app.services.infra.core_build import BuildError
from app.services.lockdown import setup
from app.services.lockdown.inspect import NEEDS

from .helpers import ChangingServer, grant
from .test_one_login import SITE
from .test_routes import ADDRESS, FP, PASSWORD, STUDENTS, server, user  # noqa: F401 (fixtures)

BASE = "/api/team-proxmox/setup"
CARD = "nic1"


class NewServer(ChangingServer):
    """Proxmox straight from its installer: root, one bridge, a second card."""

    def __init__(self):
        super().__init__(students=())
        self.users = {"root@pam": {"enable": 1}}
        self.groups, self.pools, self.acl, self.guests = [], [], [], {}
        self.roles = {r: p for r, p in self.roles.items() if not r.startswith("Student")}
        self.storage = ["local", "local-lvm"]
        self.network = [{"iface": "nic0", "type": "eth"}, {"iface": CARD, "type": "eth"},
                        {"iface": "vmbr0", "type": "bridge", "address": "10.0.0.5", "bridge_ports": "nic0"}]
        self.tokens: list[str] = []
        self.applied = 0
        self.pending = False

    def get(self, path, /, **params):
        if path == f"access/users/{setup.USER}/token":
            return [{"tokenid": t} for t in self.tokens]
        return super().get(path, **params)

    def pending_network(self, node):
        return self.pending

    def wait_task(self, node, upid, timeout_s):
        assert upid == "UPID:net"

    def post(self, path, data=None):
        if path == "nodes/pve-a/network":
            self.changes.append(("post", path, data))
            self.network.append(dict(data))
        elif path == "access/users" and data["userid"] == setup.USER:
            assert "password" not in data
            self.users[setup.USER] = {"enable": 1}
        elif path == f"access/users/{setup.USER}/token/{setup.TOKEN}":
            assert setup.TOKEN not in self.tokens and data["privsep"] == 0
            self.tokens.append(setup.TOKEN)
            return {"value": f"secret-{uuid4().hex}"}
        else:
            return super().post(path, data)

    def put(self, path, data=None):
        if path == "nodes/pve-a/network":
            self.applied += 1
            return "UPID:net"
        return super().put(path, data)

    def delete(self, path, **params):
        if path.startswith(f"access/users/{setup.USER}/token/"):
            self.tokens.remove(path.split("/")[-1])
        else:
            super().delete(path, **params)


@pytest.fixture
def new(db, user, monkeypatch):  # noqa: F811
    fake = NewServer()
    monkeypatch.setattr(team_proxmox, "presented_fingerprint", lambda host: FP)
    monkeypatch.setattr(team_proxmox, "typed_write_api", lambda *a: fake)
    monkeypatch.setattr(team_server_setup.range_feed, "send_soon", lambda by: None)
    return fake


@pytest.fixture
def team(db, user):  # noqa: F811
    from app.core.security import hash_password
    from app.models.enums import RoleType
    team = Team(name=f"Team {uuid4().hex[:6]}")
    ana = User(username=STUDENTS[0], password_hash=hash_password("pw-not-used-12"), role=RoleType.player,
               platform_roles=["player"])
    db.add_all([team, ana])
    db.flush()
    db.add(TeamMember(team_id=team.id, user_id=ana.id))
    db.flush()
    return team


def body(**extra):
    return {"ip": ADDRESS, "name": "pve-new", "username": "root@pam", "password": PASSWORD, "fingerprint": FP, **extra}


def asset_at(db):
    return db.query(RangeAsset).filter(RangeAsset.mgmt_address == ADDRESS).one()


def test_looking_changes_nothing(client, db, new):
    seen = client.post(f"{BASE}/look", json=body(one_login=True)).json()
    assert seen["in_use"] is False and seen["bridge"] == {"missing": True, "cards": [CARD]}
    assert any("students-forgerange" in s for s in seen["plan"]["steps"])
    assert not new.changes and not db.query(RangeAsset).filter(RangeAsset.mgmt_address == ADDRESS).count()


def test_the_whole_way_without_a_team(client, db, new, monkeypatch):
    seen = client.post(f"{BASE}/look", json=body(one_login=True)).json()
    begun = client.post(f"{BASE}/start", json=body(bridge_card=CARD)).json()
    assert begun["error"] == "" and new.applied == 1
    made = next(i for i in new.network if i["iface"] == "vmbr1")
    assert made["bridge_ports"] == CARD and made["bridge_vlan_aware"] == 1 and "address" not in made
    one = f"/api/team-proxmox/servers/{begun['asset_id']}"
    login = {"username": "root@pam", "password": PASSWORD, "fingerprint": FP}
    assert client.post(f"{one}/one-login", json={**login, "site": SITE}).json()["on"] is True
    # The list shown before anything was changed is still the one that runs.
    locked = client.post(f"{one}/lock", json={**login, "plan": seen["plan"]["key"]})
    assert locked.status_code == 200, locked.text
    assert locked.json()["failed"] == "" and locked.json()["report"]["locked"] is True
    assert [p["account"] for p in locked.json()["passwords"]] == ["instructor@pve"]


def test_what_is_saved(client, db, new, team):
    begun = client.post(f"{BASE}/start", json=body(team_id=str(team.id))).json()
    asset = asset_at(db)
    assert str(asset.id) == begun["asset_id"] and asset.kind == "hypervisor" and asset.zone == "seat"
    assert db.query(TeamAsset).filter(TeamAsset.asset_id == asset.id).one().team_id == team.id
    node = db.query(ProxmoxNode).filter(ProxmoxNode.ip_address == ADDRESS).one()
    assert node.username == setup.TOKEN_ID and node.role == "blue" and node.tls_fingerprint
    assert fernet_decrypt(node.password_encrypted).startswith("secret-")
    for line in db.query(AdminEvent).filter(AdminEvent.server == asset.name):
        assert PASSWORD not in (line.detail or "") and "secret-" not in (line.detail or "")
    # Again: a fresh token, no second server.
    assert client.post(f"{BASE}/start", json=body(team_id=str(team.id))).json()["error"] == ""
    assert new.tokens == [setup.TOKEN] and asset_at(db).id == asset.id


def test_its_own_login_can_read_all_the_check_needs_and_only_take_snapshots():
    needed = {p for privs in NEEDS.values() for p in privs}
    assert needed <= set(setup.PRIVS)
    # Snapshots: an event takes them when it starts (team_snapshots.py).
    assert [p for p in setup.PRIVS if not p.endswith(".Audit")] == ["VM.Snapshot"]


def test_an_old_saved_root_password_is_replaced(client, db, new):
    db.add(ProxmoxNode(name="old", ip_address=ADDRESS, api_url=f"https://{ADDRESS}:8006/api2/json", role="blue",
                       username="root@pam", password_encrypted="x"))
    db.flush()
    client.post(f"{BASE}/start", json=body())
    node = db.query(ProxmoxNode).filter(ProxmoxNode.ip_address == ADDRESS).one()
    assert node.username == setup.TOKEN_ID and node.password_encrypted != "x"


def test_just_add_it_touches_nothing(client, db, new, team):
    r = client.post(f"{BASE}/add", json={"ip": ADDRESS, "name": "pve-new", "team_id": str(team.id)})
    assert r.status_code == 201 and not new.calls and not new.changes
    listed = {s["name"]: s for s in client.get("/api/team-proxmox/servers").json()}
    assert listed["pve-new"]["team_name"] == team.name and listed["pve-new"]["saved_login"] is None


def test_a_server_that_has_a_team_already_keeps_it(client, db, new, server):  # noqa: F811
    """"Just add it" first, set up later: the team's players count without picking the team again."""
    new.users["ana@pve"] = {"enable": 1}
    new.users[f"{STUDENTS[0]}@pve"] = {"enable": 1}
    seen = client.post(f"{BASE}/look", json=body(name="")).json()
    assert f"Turn off the account {STUDENTS[0]}@pve (it isn't deleted)" not in seen["plan"]["steps"]
    begun = client.post(f"{BASE}/start", json=body(name="", bridge_card=CARD)).json()
    assert begun["asset_id"] == str(server.id)
    locked = client.post(f"/api/team-proxmox/servers/{server.id}/lock", json={
        "username": "root@pam", "password": PASSWORD, "fingerprint": FP, "plan": seen["plan"]["key"]})
    assert locked.status_code == 200 and locked.json()["failed"] == ""


def test_a_server_in_use_says_so(client, new):
    new.users["old@pve"] = {"enable": 1}
    assert client.post(f"{BASE}/look", json=body()).json()["in_use"] is True


@pytest.mark.parametrize("role", ["practice", "infrastructure", "red"])
def test_a_server_that_does_another_job_is_refused(client, db, new, role):
    db.add(ProxmoxNode(name="busy", ip_address=ADDRESS, api_url=f"https://{ADDRESS}:8006/api2/json", role=role,
                       username="forgerange@pve!practice", password_encrypted="x"))
    db.flush()
    for call in ("look", "start", "add"):
        assert client.post(f"{BASE}/{call}", json=body()).status_code == 409
    assert not new.changes


def test_another_teams_server_is_not_taken(client, db, new, server):  # noqa: F811
    team = Team(name=f"Team {uuid4().hex[:6]}")
    db.add(team)
    db.flush()
    assert client.post(f"{BASE}/add", json={"ip": ADDRESS, "team_id": str(team.id)}).status_code == 409


def test_a_students_login_or_a_changed_certificate_stops_it(client, new, monkeypatch):
    new.users["ana@pve"] = {"enable": 1}
    new.acl.append(grant("/", "user", "root@pam", "Administrator"))
    assert client.post(f"{BASE}/start", json=body(username="ana@pve")).status_code == 422
    monkeypatch.setattr(team_proxmox, "presented_fingerprint", lambda host: FP.replace("AA", "BB"))
    assert client.post(f"{BASE}/start", json=body()).status_code == 409
    assert not new.changes


def test_a_cluster_is_refused(client, new):
    new.nodes = ["pve-a", "pve-b"]
    assert client.post(f"{BASE}/start", json=body()).status_code == 409 and not new.changes


@pytest.mark.parametrize("card", ["nic0", "nope"])
def test_only_a_free_card_is_used(client, new, card):
    begun = client.post(f"{BASE}/start", json=body(bridge_card=card)).json()
    assert "free network card" in begun["error"] and new.applied == 0


def test_someone_elses_unapplied_network_changes_are_left_alone(client, db, new):
    new.pending = True
    begun = client.post(f"{BASE}/start", json=body(bridge_card=CARD)).json()
    assert "never applied" in begun["error"] and new.applied == 0 and not new.tokens
    assert asset_at(db).name == "pve-new"           # in the list, so setup can run again


def test_free_cards():
    def eth(name, **more):
        return {"iface": name, "type": "eth", **more}
    cards = [eth("a"), eth("b"), eth("c"), eth("d"), eth("e", cidr="10.0.0.2/24"), eth("f"), eth("g"),
             {"iface": "bond0", "type": "bond", "slaves": "b c"}, {"iface": "d.10", "type": "vlan"},
             {"iface": "v", "type": "vlan", "vlan-raw-device": "f"}, {"iface": "vmbr0", "type": "bridge",
                                                                       "bridge_ports": "bond0 g.5"}]
    assert setup.free_cards(cards) == ["a"]


# ------------------------------------------------------------------ trusting the range over SSH

@pytest.fixture
def untrusting(new, monkeypatch):
    """The server refuses ForgeRange's certificate until the range root is on it."""
    new.trusted = False

    def auth_url(data):
        if not new.trusted:
            raise RuntimeError("certificate verify failed")
        return ChangingServer.auth_url(new, data)
    monkeypatch.setattr(new, "auth_url", auth_url)
    return new


def turn_on(client, **extra):
    asset_id = client.post(f"{BASE}/start", json=body()).json()["asset_id"]
    login = {"username": "root@pam", "password": PASSWORD, "fingerprint": FP}
    return client.post(f"/api/team-proxmox/servers/{asset_id}/one-login", json={**login, "site": SITE, **extra}).json()


def test_it_fixes_the_certificate_over_ssh_and_tests_again(client, untrusting, monkeypatch, tmp_path):
    root = tmp_path / "root.crt"
    root.write_bytes(b"the root")
    monkeypatch.setattr(setup, "ROOT_CERTIFICATE", root)
    seen = []

    class Shell:
        def __init__(self, *login):
            seen.append(login)

        def put(self, data, path, mode):
            seen.append((data, path, mode))

        def run(self, command, timeout):
            untrusting.trusted = True
            return 0, b""

        def close(self):
            seen.append("closed")
    monkeypatch.setattr(team_proxmox, "SshShell", Shell)
    assert turn_on(client, ssh_fingerprint="SHA256:x")["on"] is True
    assert seen == [(ADDRESS, 22, "root", PASSWORD, "SHA256:x"), (b"the root", setup.CERTIFICATE_ON_SERVER, 0o644),
                    "closed"]


def test_without_a_confirmed_ssh_key_it_never_uses_ssh(client, untrusting, monkeypatch):
    def never(*a):
        raise AssertionError("no SSH")
    monkeypatch.setattr(team_proxmox, "SshShell", never)
    answer = turn_on(client)
    assert answer["on"] is False and answer["command"]


def test_when_ssh_fails_one_login_stays_off_and_says_why(client, untrusting, monkeypatch):
    def refuse(*a):
        raise BuildError("The host did not take that password.")
    monkeypatch.setattr(team_proxmox, "SshShell", refuse)
    answer = turn_on(client, ssh_fingerprint="SHA256:x")
    assert answer["on"] is False and "did not take that password" in answer["error"]
    assert "forgerange" not in untrusting.realms


def test_downloads_need_a_staff_login_and_are_logged(client, db, new, monkeypatch):
    class Fake:
        started, already, failed = ["Ubuntu"], [], ["Kali installer: not enough room"]

        def __init__(self, api, node):
            assert node == "pve-a"

        def run(self, *, kali):
            assert kali is True
    monkeypatch.setattr(team_server_setup, "Downloads", Fake)
    r = client.post(f"{BASE}/downloads", json=body(kali=True))
    assert r.status_code == 200 and r.json()["started"] == ["Ubuntu"]
    line = db.query(AdminEvent).filter(AdminEvent.kind == "server.downloads", AdminEvent.server == "pve-new").one()
    assert line.ok is False and "not enough room" in line.detail and PASSWORD not in line.detail
