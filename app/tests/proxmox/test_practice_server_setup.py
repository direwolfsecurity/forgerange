"""Setting up a practice Proxmox server from ForgeRange with the root password
typed once: every step against a fake Proxmox API, and the admin routes."""

import pytest
from sqlalchemy.orm import Session

from app.core.security import fernet_decrypt
from app.db import engine
from app.models import ProxmoxNode
from app.routes import practice_servers
from app.services.practice.server_setup import (
    BACKUP_STORAGE, BackupServer, PracticeServerSetup, SetupError, SetupOptions,
)

FP = ":".join(["AA"] * 32)
PBS_FP = ":".join(["BB"] * 32)
SECRET = "0f1e2d3c-1111-2222-3333-444455556666"
ROOT_PASSWORD = "root-pw-not-real-91"


class FakeProxmox:
    """A standalone Proxmox node, as its REST API shows it."""

    def __init__(self, version="9.1.1", templates=False, backups=(), nodes=("opti1",)):
        self.version = version
        self.nodes = list(nodes)
        self.storages = {"local": {"storage": "local", "type": "dir"},
                         "local-lvm": {"storage": "local-lvm", "type": "lvmthin"}}
        self.pools: set[str] = set()
        self.network = {"vmbr0": {"iface": "vmbr0", "type": "bridge", "bridge_ports": "eno1"}}
        self.pending_network: list[str] = []
        self.roles: dict[str, str] = {}
        self.users: set[str] = {"root@pam"}
        self.acl: set[tuple] = set()
        self.tokens: dict[str, str] = {}
        self.vms: dict[int, dict] = {}
        if templates:
            self.vms[9001] = {"vmid": 9001, "name": "practice-kali", "template": 1}
            self.vms[9002] = {"vmid": 9002, "name": "practice-target", "template": 1}
        self.backups = [dict(b) for b in backups]
        self.calls: list[tuple] = []
        self._tokens_made = 0

    # -- RootApi --
    def get(self, path, **params):
        n = self.nodes[0]
        if path == "version":
            return {"version": self.version}
        if path == "nodes":
            return [{"node": x} for x in self.nodes]
        if path == f"nodes/{n}/storage" or path == "storage":
            return list(self.storages.values())
        if path == "pools":
            return [{"poolid": p} for p in self.pools]
        if path == f"nodes/{n}/network":
            return list(self.network.values())
        if path == "access/roles":
            return [{"roleid": r} for r in self.roles]
        if path == "access/users":
            return [{"userid": u} for u in self.users]
        if path == "access/acl":
            return [{"path": p, "roleid": r, "ugid": u} for p, r, u, _ in self.acl]
        if path == "access/users/forgerange@pve/token":
            return [{"tokenid": t} for t in self.tokens]
        if path == f"nodes/{n}/qemu":
            return list(self.vms.values())
        if path == f"nodes/{n}/storage/{BACKUP_STORAGE}/content":
            assert params == {"content": "backup"}
            return list(self.backups)
        if path.startswith(f"nodes/{n}/qemu/") and path.endswith("/config"):
            vmid = int(path.split("/")[3])
            return {"template": self.vms[vmid].get("template", 0)}
        raise AssertionError(f"unexpected GET {path}")

    def post(self, path, data=None):
        n = self.nodes[0]
        self.calls.append(("POST", path, data))
        data = data or {}
        if path == "pools":
            self.pools.add(data["poolid"])
        elif path == f"nodes/{n}/network":
            self.network[data["iface"]] = {"iface": data["iface"], "type": "bridge"}
            self.pending_network.append(data["iface"])
        elif path == "access/roles":
            self.roles[data["roleid"]] = data["privs"]
        elif path == "access/users":
            self.users.add(data["userid"])
        elif path == "access/users/forgerange@pve/token/practice":
            assert data["privsep"] == 0
            self._tokens_made += 1
            value = f"secret-{self._tokens_made}"
            self.tokens["practice"] = value
            return {"full-tokenid": "forgerange@pve!practice", "value": value}
        elif path == "storage":
            self.storages[data["storage"]] = dict(data)
        elif path == f"nodes/{n}/vzdump":
            vmid = int(data["vmid"])
            assert data["storage"] == BACKUP_STORAGE
            self.backups.append({"vmid": vmid, "volid": f"{BACKUP_STORAGE}:backup/vm/{vmid}/2026-12-06T13:00:00Z",
                                 "ctime": 100})
            return "UPID:vzdump"
        elif path == f"nodes/{n}/qemu":
            vmid = data["vmid"]
            assert data["archive"].startswith(f"{BACKUP_STORAGE}:backup/vm/{vmid}/")
            names = {9001: "practice-kali", 9002: "practice-target"}
            self.vms[vmid] = {"vmid": vmid, "name": names[vmid], "template": 1, "pool": data["pool"],
                              "storage": data["storage"], "archive": data["archive"]}
            return "UPID:restore"
        elif path.endswith("/template"):
            self.vms[int(path.split("/")[3])]["template"] = 1
        else:
            raise AssertionError(f"unexpected POST {path}")
        return None

    def put(self, path, data=None):
        n = self.nodes[0]
        self.calls.append(("PUT", path, data))
        data = data or {}
        if path == f"nodes/{n}/network":
            self.pending_network = []
            return "UPID:apply"
        if path.startswith("access/roles/"):
            self.roles[path.rsplit("/", 1)[1]] = data["privs"]
        elif path == "access/acl":
            self.acl.add((data["path"], data["roles"], data["users"], data["propagate"]))
        elif path == f"storage/{BACKUP_STORAGE}":
            self.storages[BACKUP_STORAGE].update(data)
        else:
            raise AssertionError(f"unexpected PUT {path}")
        return None

    def delete(self, path, **params):
        self.calls.append(("DELETE", path, params))
        if path == "access/users/forgerange@pve/token/practice":
            del self.tokens["practice"]
        elif path == f"storage/{BACKUP_STORAGE}":
            del self.storages[BACKUP_STORAGE]
        else:
            raise AssertionError(f"unexpected DELETE {path}")

    def wait_task(self, node, upid, timeout_s):
        self.calls.append(("WAIT", upid))


PBS = BackupServer(server="10.10.35.7", port=8007, datastore="labs", username="forgerange@pbs!practice",
                   secret="pbs-secret", fingerprint=PBS_FP)
OLD_BACKUPS = [
    {"vmid": 9001, "volid": f"{BACKUP_STORAGE}:backup/vm/9001/2026-12-06T10:00:00Z", "ctime": 10},
    {"vmid": 9001, "volid": f"{BACKUP_STORAGE}:backup/vm/9001/2026-12-06T12:00:00Z", "ctime": 20},
    {"vmid": 9002, "volid": f"{BACKUP_STORAGE}:backup/vm/9002/2026-12-06T12:00:00Z", "ctime": 20},
    {"vmid": 101, "volid": f"{BACKUP_STORAGE}:backup/vm/101/x", "ctime": 99},
]


def setup(pve, backup=PBS, **opts):
    lines = []
    result = PracticeServerSetup(pve, SetupOptions(backup=backup, **opts), say=lines.append).run()
    return result, lines


def test_a_fresh_server_is_set_up_and_gets_its_templates_from_the_backup_server():
    pve = FakeProxmox(backups=OLD_BACKUPS)
    result, lines = setup(pve)
    assert result.node == "opti1" and result.token_secret == "secret-1"
    assert pve.pools == {"practice"}
    bridges = [b for b in pve.network if b != "vmbr0"]
    assert bridges == [f"vmbr{n}" for n in range(1001, 1021)] and pve.pending_network == []
    privs = pve.roles["ForgeRangePractice"].split(",")
    assert "VM.GuestAgent.FileWrite" in privs and "VM.Monitor" not in privs and "Sys.Modify" not in privs
    assert "forgerange@pve" in pve.users
    assert ("/pool/practice", "ForgeRangePractice", "forgerange@pve", 1) in pve.acl
    assert ("/storage/local-lvm", "PVEDatastoreUser", "forgerange@pve", 0) in pve.acl
    assert ("/nodes/opti1", "PVEAuditor", "forgerange@pve", 0) in pve.acl
    assert ("/sdn/zones/localnetwork/vmbr1020", "PVESDNUser", "forgerange@pve", 0) in pve.acl
    assert not any(a[0] in ("/", "/vms", "/nodes") for a in pve.acl)
    # Template copy (template_sync.py): back up, and see/restore every backup.
    assert "VM.Backup" in privs
    assert (f"/storage/{BACKUP_STORAGE}", "PVEDatastoreAdmin", "forgerange@pve", 0) in pve.acl
    store = pve.storages[BACKUP_STORAGE]
    assert store["type"] == "pbs" and store["server"] == "10.10.35.7" and store["nodes"] == "opti1"
    # The newest backup of each template, restored into the pool on the lab storage.
    assert pve.vms[9001]["archive"].endswith("2026-12-06T12:00:00Z")
    assert pve.vms[9001]["pool"] == "practice" and pve.vms[9001]["storage"] == "local-lvm"
    assert result.templates == {9001: "restored", 9002: "restored"}
    assert lines[-1] == "Done"


def test_a_server_with_templates_backs_them_up_once():
    pve = FakeProxmox(templates=True)
    result, _ = setup(pve)
    assert result.backed_up == [9001, 9002] and result.templates == {9001: "here", 9002: "here"}
    assert {b["vmid"] for b in pve.backups} == {9001, 9002}
    # Run again: everything is there, nothing made twice, a fresh token.
    calls_before = len(pve.calls)
    again, lines = setup(pve)
    assert again.backed_up == [] and again.token_secret == "secret-2"
    new_calls = [c for c in pve.calls[calls_before:] if c[0] != "WAIT"]
    kinds = {(c[0], c[1]) for c in new_calls}
    assert kinds <= {("PUT", "access/roles/ForgeRangePractice"), ("DELETE", "access/users/forgerange@pve/token/practice"),
                     ("POST", "access/users/forgerange@pve/token/practice"), ("PUT", f"storage/{BACKUP_STORAGE}")}
    assert "Pool practice: already there" in lines


def test_proxmox_8_gets_vm_monitor():
    pve = FakeProxmox(version="8.4.1")
    setup(pve, backup=None)
    privs = pve.roles["ForgeRangePractice"].split(",")
    assert "VM.Monitor" in privs and "VM.GuestAgent.Audit" not in privs


def test_without_a_backup_server_missing_templates_are_reported():
    pve = FakeProxmox()
    result, lines = setup(pve, backup=None)
    assert result.templates == {9001: "missing", 9002: "missing"}
    assert any("build-templates.sh" in line for line in lines)
    assert BACKUP_STORAGE not in pve.storages


@pytest.mark.parametrize("pve, message", [
    (FakeProxmox(version="7.4"), "too old"),
    (FakeProxmox(nodes=("a", "b")), "standalone"),
])
def test_refuses_what_it_cannot_set_up(pve, message):
    with pytest.raises(SetupError, match=message):
        setup(pve)
    assert pve.calls == []


def test_refuses_a_bridge_with_a_network_card_and_a_missing_storage():
    pve = FakeProxmox()
    pve.network["vmbr1005"] = {"iface": "vmbr1005", "bridge_ports": "eno2"}
    with pytest.raises(SetupError, match="vmbr1005 already exists"):
        setup(pve)
    with pytest.raises(SetupError, match="no storage called fast"):
        setup(FakeProxmox(), storage="fast")


def test_refuses_to_take_over_a_vm_that_is_not_the_template():
    pve = FakeProxmox()
    pve.vms[9001] = {"vmid": 9001, "name": "teachers-vm", "template": 0}
    with pytest.raises(SetupError, match="teachers-vm"):
        setup(pve)
    assert pve.vms[9001]["name"] == "teachers-vm"


def test_a_moved_backup_server_is_added_again():
    pve = FakeProxmox(templates=True)
    setup(pve)
    moved = BackupServer(**{**PBS.__dict__, "server": "10.10.35.8"})
    setup(pve, backup=moved)
    assert ("DELETE", f"storage/{BACKUP_STORAGE}", {}) in pve.calls
    assert pve.storages[BACKUP_STORAGE]["server"] == "10.10.35.8"


# -- routes ------------------------------------------------------------------------


@pytest.fixture
def db():
    connection = engine.connect()
    transaction = connection.begin()
    session = Session(bind=connection, join_transaction_mode="create_savepoint")
    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()


class Shared:
    def __init__(self, db):
        self.db = db

    def __call__(self):
        return self

    def __enter__(self):
        return self.db

    def __exit__(self, *exc):
        return False


@pytest.fixture
def fakes(monkeypatch, db):
    pve = FakeProxmox(backups=OLD_BACKUPS)
    seen = {}

    def root_api(api_url, fingerprint, username, password):
        seen.update(api_url=api_url, fingerprint=fingerprint, username=username, password=password)
        return pve

    monkeypatch.setattr(practice_servers, "presented_fingerprint", lambda host, port: FP if port == 8006 else PBS_FP)
    monkeypatch.setattr(practice_servers, "make_root_api", root_api)
    monkeypatch.setattr(practice_servers, "SessionLocal", Shared(db))
    # Run the setup at once, so a test sees the finished job.
    monkeypatch.setattr(practice_servers, "start_thread", lambda target, args, name: target(*args))
    practice_servers.JOBS.clear()
    return pve, seen


def test_the_whole_setup_from_the_admin_page(client, db, fakes):
    pve, seen = fakes
    fp = client.post("/api/practice-servers/fingerprint", json={"ip": "10.10.35.210"}).json()
    assert fp == {"fingerprint": FP, "api_url": "https://10.10.35.210:8006/api2/json"}

    pbs_fp = client.post("/api/practice-servers/fingerprint", json={"ip": "10.10.35.7", "port": 8007}).json()
    r = client.put("/api/practice-servers/backup-server", json={
        "server": "10.10.35.7", "datastore": "labs", "username": "forgerange@pbs!practice",
        "secret": f"│ {SECRET} │", "fingerprint": pbs_fp["fingerprint"]})
    assert r.status_code == 200 and "secret" not in str(r.json()) and SECRET not in r.text

    r = client.post("/api/practice-servers", json={"ip": "10.10.35.210", "password": ROOT_PASSWORD, "fingerprint": FP})
    assert r.status_code == 202, r.text
    job = client.get(f"/api/practice-servers/jobs/{r.json()['job_id']}").json()
    assert job["state"] == "done", job
    assert ROOT_PASSWORD not in str(job)
    assert seen == {"api_url": "https://10.10.35.210:8006/api2/json", "fingerprint": FP, "username": "root@pam",
                    "password": ROOT_PASSWORD}
    assert pve.storages[BACKUP_STORAGE]["password"] == SECRET

    node = db.get(ProxmoxNode, job["node_id"])
    assert node.username == "forgerange@pve!practice" and fernet_decrypt(node.password_encrypted) == "secret-1"
    assert node.practice_labs and node.role == "practice" and node.tls_fingerprint == FP and node.name == "opti1"
    assert ROOT_PASSWORD not in node.password_encrypted

    # Again (a new token): the same node is updated, not a second one made.
    r = client.post("/api/practice-servers", json={"ip": "10.10.35.210", "password": ROOT_PASSWORD, "fingerprint": FP,
                                                    "name": "opti-210"})
    job2 = client.get(f"/api/practice-servers/jobs/{r.json()['job_id']}").json()
    assert job2["node_id"] == job["node_id"]
    db.refresh(node)
    assert node.name == "opti-210" and fernet_decrypt(node.password_encrypted) == "secret-2"


def test_a_changed_certificate_stops_before_the_password_is_sent(client, fakes):
    _, seen = fakes
    other = ":".join(["CC"] * 32)
    r = client.post("/api/practice-servers", json={"ip": "10.10.35.210", "password": ROOT_PASSWORD, "fingerprint": other})
    assert r.status_code == 409 and seen == {}


def test_a_failed_setup_says_why(client, fakes):
    pve, _ = fakes
    pve.version = "7.0"
    r = client.post("/api/practice-servers", json={"ip": "10.10.35.210", "password": ROOT_PASSWORD, "fingerprint": FP})
    job = client.get(f"/api/practice-servers/jobs/{r.json()['job_id']}").json()
    assert job["state"] == "failed" and "too old" in job["error"] and job["node_id"] is None


def test_not_an_ip_and_only_platform_admins(client, auth_as, db, fakes):
    assert client.post("/api/practice-servers/fingerprint", json={"ip": "opti; rm -rf"}).status_code == 422
    from .helpers import make_org, make_user
    from app.models.enums import RoleType
    auth_as(make_user(RoleType.instructor, make_org(db).id))
    assert client.post("/api/practice-servers/fingerprint", json={"ip": "10.10.35.210"}).status_code == 403
    assert client.get("/api/practice-servers/backup-server").status_code == 403


# -- the real API wrapper, with requests faked -----------------------------------------


class Reply:
    def __init__(self, status, data):
        self.status_code, self._data = status, data
        self.text = str(data)

    def json(self):
        return {"data": self._data}


def test_root_api_logs_in_with_a_ticket_and_waits_for_tasks(monkeypatch):
    import requests
    from app.services.practice.server_setup import ProxmoxRootApi

    sent = []
    statuses = iter([{"status": "running"}, {"status": "stopped", "exitstatus": "OK"}])

    def request(self, method, url, **kwargs):
        sent.append((method, url, kwargs.get("data"), kwargs.get("params")))
        if url.endswith("/access/ticket"):
            return Reply(200, {"ticket": "PVE:root@pam:T", "CSRFPreventionToken": "C"})
        if "/tasks/" in url:
            return Reply(200, next(statuses))
        return Reply(200, {"version": "9.1.1"})

    monkeypatch.setattr(requests.Session, "request", request)
    monkeypatch.setattr("app.services.practice.server_setup.time.sleep", lambda s: None)
    api = ProxmoxRootApi("https://10.10.35.210:8006/api2/json", FP, "root@pam", ROOT_PASSWORD)
    assert api.session.headers["CSRFPreventionToken"] == "C"
    assert api.get("version") == {"version": "9.1.1"}
    api.wait_task("opti1", "UPID:opti1:0001:vzdump::root@pam:", 60)
    assert sent[-1][1].endswith("/nodes/opti1/tasks/UPID%3Aopti1%3A0001%3Avzdump%3A%3Aroot%40pam%3A/status")
    assert not hasattr(api, "password")


@pytest.mark.parametrize("status, data, message", [
    (401, None, "refused that username"),
    (200, {"ticket": "PVE:!tfa!x", "CSRFPreventionToken": "C", "NeedTFA": 1}, "two-factor"),
])
def test_root_api_login_problems(monkeypatch, status, data, message):
    import requests
    from app.services.practice.server_setup import ProxmoxRootApi, RootLoginFailed

    monkeypatch.setattr(requests.Session, "request", lambda self, m, u, **k: Reply(status, data))
    with pytest.raises(RootLoginFailed, match=message):
        ProxmoxRootApi("https://10.10.35.210:8006/api2/json", FP, "root@pam", ROOT_PASSWORD)
