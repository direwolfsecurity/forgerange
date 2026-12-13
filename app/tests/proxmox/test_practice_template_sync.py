# Template copy through the backup server (app/services/practice/template_sync.py),
# against fake Proxmox servers that share one fake backup server.

from __future__ import annotations

from app.services.practice.template_sync import (
    BACKUP_NOTE, Server, TemplateSync, disk_storage, wanted_templates,
)


class FakePbs:
    def __init__(self):
        self.backups: list[dict] = []
        self.clock = 1000

    def add(self, vmid: int, name: str, config: dict) -> None:
        self.clock += 1
        self.backups.append({"vmid": vmid, "volid": f"forgerange-pbs:backup/vm/{vmid}/{self.clock}",
                             "ctime": self.clock, "notes": BACKUP_NOTE + name, "config": dict(config)})


class FakeServer:
    def __init__(self, node: str, pbs: FakePbs | None, vms: dict[int, dict] | None = None):
        self.node = node
        self.pbs = pbs
        self.vms = {k: dict(v) for k, v in (vms or {}).items()}
        self.calls: list[tuple] = []

    # ServerApi
    def get(self, path: str, **params):
        parts = path.split("/")
        if path == f"nodes/{self.node}/qemu":
            return [{"vmid": k, "name": v.get("name"), "template": v.get("template", 0)} for k, v in self.vms.items()]
        if path.endswith("/config"):
            return dict(self.vms[int(parts[3])])
        if path.endswith("/status") and "storage" in parts:
            if self.pbs is None:
                raise RuntimeError("storage forgerange-pbs does not exist")
            return {"active": 1}
        if path.endswith("/content") and "storage" in parts:
            if self.pbs is None:
                raise RuntimeError("storage forgerange-pbs does not exist")
            items = self.pbs.backups
            if "vmid" in params:
                items = [b for b in items if b["vmid"] == int(params["vmid"])]
            return [{k: v for k, v in b.items() if k != "config"} for b in items]
        raise AssertionError(f"unexpected GET {path}")

    def post(self, path: str, data: dict | None = None):
        data = data or {}
        self.calls.append(("POST", path, data))
        parts = path.split("/")
        if path.endswith("/vzdump"):
            vmid = int(data["vmid"])
            self.pbs.add(vmid, self.vms[vmid]["name"], self.vms[vmid])
            return "UPID:vzdump"
        if path == f"nodes/{self.node}/qemu":
            assert data["vmid"] not in self.vms
            backup = next(b for b in self.pbs.backups if b["volid"] == data["archive"])
            config = dict(backup["config"])
            config["scsi0"] = f"{data['storage']}:base-{data['vmid']}-disk-0,size=10G"
            self.vms[int(data["vmid"])] = config
            return "UPID:restore"
        if path.endswith("/clone"):
            old = self.vms[int(parts[3])]
            self.vms[int(data["newid"])] = {**old, "name": data["name"], "template": 0}
            return "UPID:clone"
        if path.endswith("/template"):
            self.vms[int(parts[3])]["template"] = 1
            return None
        raise AssertionError(f"unexpected POST {path}")

    def delete(self, path: str, **params):
        self.calls.append(("DELETE", path, params))
        del self.vms[int(path.split("/")[3])]
        return "UPID:delete"

    def wait_task(self, node: str, upid: str, timeout_s: int) -> None:
        pass


KALI = {"name": "practice-kali", "template": 1, "scsi0": "local-lvm:base-9001-disk-0,size=40G"}
TARGET = {"name": "practice-target", "template": 1, "scsi0": "local-lvm:base-9002-disk-0,size=10G"}


def base_vms() -> dict[int, dict]:
    return {9001: KALI, 9002: TARGET}


def servers(*fakes: FakeServer) -> list[Server]:
    return [Server(name=f.node, node=f.node, api=f) for f in fakes]


def test_a_lab_template_built_on_one_server_reaches_the_others():
    pbs = FakePbs()
    pve6 = FakeServer("pve6", pbs, {**base_vms(), 9101: {"name": "apache-path-traversal", "template": 1}})
    pve7 = FakeServer("pve7", pbs, base_vms())
    pve8 = FakeServer("pve8", pbs, base_vms())
    report = TemplateSync(servers(pve6, pve7, pve8), {"apache-path-traversal"}).run()

    assert report.backed_up.count("apache-path-traversal") == 1
    for fake in (pve7, pve8):
        assert fake.vms[9101]["name"] == "apache-path-traversal"
        assert fake.vms[9101]["template"] == 1
    assert report.templates["apache-path-traversal"] == {"pve6": "here", "pve7": "restored", "pve8": "restored"}
    assert report.numbers["apache-path-traversal"] == 9101


def test_base_templates_are_backed_up_and_restored_too():
    pbs = FakePbs()
    pve6 = FakeServer("pve6", pbs, base_vms())
    pve7 = FakeServer("pve7", pbs, {})
    TemplateSync(servers(pve6, pve7), set()).run()
    assert set(pve7.vms) == {9001, 9002}


def test_a_template_with_a_low_number_is_moved_to_a_fixed_number_first():
    # build.sh used to take the next free number (100, 101 on pve6).
    pbs = FakePbs()
    pve6 = FakeServer("pve6", pbs, {**base_vms(), 100: {"name": "apache-path-traversal", "template": 1},
                                    101: {"name": "know-your-ports", "template": 1}})
    pve7 = FakeServer("pve7", pbs, base_vms())
    report = TemplateSync(servers(pve6, pve7), {"apache-path-traversal", "know-your-ports"}).run()

    assert 100 not in pve6.vms and 101 not in pve6.vms
    numbers = report.numbers
    assert sorted(numbers[n] for n in ("apache-path-traversal", "know-your-ports")) == [9100, 9101]
    for name in ("apache-path-traversal", "know-your-ports"):
        assert pve6.vms[numbers[name]] == {**pve6.vms[numbers[name]], "name": name, "template": 1}
        assert pve7.vms[numbers[name]]["name"] == name


def test_no_move_while_labs_are_running_on_that_server():
    pbs = FakePbs()
    pve6 = FakeServer("pve6", pbs, {**base_vms(), 100: {"name": "know-your-ports", "template": 1},
                                    101011: {"name": "pr-vmbr1001-kali", "template": 0}})
    pve7 = FakeServer("pve7", pbs, base_vms())
    report = TemplateSync(servers(pve6, pve7), {"know-your-ports"}).run()
    assert 100 in pve6.vms
    assert "know-your-ports" not in report.backed_up
    assert any("no labs are running" in p for p in report.problems)


def test_the_same_number_on_two_servers_for_two_labs_is_sorted_out():
    pbs = FakePbs()
    pve6 = FakeServer("pve6", pbs, {**base_vms(), 9101: {"name": "apache-path-traversal", "template": 1}})
    pve7 = FakeServer("pve7", pbs, {**base_vms(), 9101: {"name": "know-your-ports", "template": 1}})
    report = TemplateSync(servers(pve6, pve7), {"apache-path-traversal", "know-your-ports"}).run()
    a, k = report.numbers["apache-path-traversal"], report.numbers["know-your-ports"]
    assert a != k
    for fake in (pve6, pve7):
        names = {v["name"] for v in fake.vms.values() if v.get("template")}
        assert {"apache-path-traversal", "know-your-ports"} <= names


def test_a_vm_number_used_by_something_else_blocks_only_that_server():
    pbs = FakePbs()
    pve6 = FakeServer("pve6", pbs, {**base_vms(), 9101: {"name": "know-your-ports", "template": 1}})
    pve7 = FakeServer("pve7", pbs, {**base_vms(), 9101: {"name": "teacher-desktop", "template": 0}})
    pve8 = FakeServer("pve8", pbs, base_vms())
    report = TemplateSync(servers(pve6, pve7, pve8), {"know-your-ports"}).run()
    # 9101 is taken on pve7, so the template moves to a number free everywhere.
    n = report.numbers["know-your-ports"]
    assert n != 9101
    assert pve7.vms[9101]["name"] == "teacher-desktop"
    assert pve7.vms[n]["name"] == "know-your-ports" and pve8.vms[n]["name"] == "know-your-ports"


def test_a_server_without_the_backup_storage_is_reported_not_crashed():
    pbs = FakePbs()
    pve6 = FakeServer("pve6", pbs, {**base_vms(), 9101: {"name": "know-your-ports", "template": 1}})
    pve7 = FakeServer("pve7", None, base_vms())
    report = TemplateSync(servers(pve6, pve7), {"know-your-ports"}).run()
    assert report.templates["know-your-ports"]["pve7"] == "missing"
    assert any("pve7 cannot reach the backup server" in p for p in report.problems)


def test_look_only_changes_nothing():
    pbs = FakePbs()
    pve6 = FakeServer("pve6", pbs, {**base_vms(), 100: {"name": "know-your-ports", "template": 1}})
    pve7 = FakeServer("pve7", pbs, base_vms())
    report = TemplateSync(servers(pve6, pve7), {"know-your-ports"}).run(copy=False)
    assert pve6.calls == [] and pve7.calls == [] and pbs.backups == []
    assert report.templates["know-your-ports"] == {"pve6": "here", "pve7": "missing"}


def test_restores_go_to_the_storage_the_base_templates_use():
    pbs = FakePbs()
    pve6 = FakeServer("pve6", pbs, {**base_vms(), 9101: {"name": "know-your-ports", "template": 1}})
    pve7 = FakeServer("pve7", pbs, {9001: {**KALI, "scsi0": "fast:base-9001-disk-0"}, 9002: TARGET})
    TemplateSync(servers(pve6, pve7), {"know-your-ports"}).run()
    restore = next(c for c in pve7.calls if c[1] == "nodes/pve7/qemu")
    assert restore[2]["storage"] == "fast" and restore[2]["pool"] == "practice"


def test_running_twice_does_nothing_the_second_time():
    pbs = FakePbs()
    pve6 = FakeServer("pve6", pbs, {**base_vms(), 9101: {"name": "know-your-ports", "template": 1}})
    pve7 = FakeServer("pve7", pbs, base_vms())
    TemplateSync(servers(pve6, pve7), {"know-your-ports"}).run()
    pve6.calls.clear()
    pve7.calls.clear()
    report = TemplateSync(servers(pve6, pve7), {"know-your-ports"}).run()
    assert pve6.calls == [] and pve7.calls == [] and report.problems == []


def test_helpers():
    assert disk_storage({"ide2": "none,media=cdrom", "scsi0": "local-lvm:base-1-disk-0,size=4G"}) == "local-lvm"
    assert wanted_templates([{"machines": [{"template": "practice-kali"}, {"template": "x"}]}, {}]) == {
        "practice-kali", "x"}


# -- the admin page and the runner (runtime/practice_templates.py) --------------------

import uuid  # noqa: E402

import pytest  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.db import engine  # noqa: E402
from app.models import ProxmoxNode  # noqa: E402
from app.routes import practice_servers  # noqa: E402
from app.core.security import fernet_encrypt  # noqa: E402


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


class Shared:
    def __init__(self, db):
        self.db = db

    def __call__(self):
        return self

    def __enter__(self):
        return self.db

    def __exit__(self, *exc):
        return False


class FakeClient:
    """A ProxmoxClient stand-in: the plain API calls the copy uses."""

    def __init__(self, fake: FakeServer):
        self.fake = fake

    def discover_node_hostname(self):
        return self.fake.node

    def api_get(self, path, **params):
        return self.fake.get(path, **params)

    def api_post(self, path, data=None):
        return self.fake.post(path, data)

    def api_delete(self, path, **params):
        return self.fake.delete(path, **params)

    def wait_for_task(self, upid, *, node_hostname, timeout_s, poll_interval_s):
        pass


def test_copy_now_from_the_admin_page(client, db, monkeypatch):
    pbs = FakePbs()
    fakes = {}
    for name, vms in (("opti-206", base_vms()), ("opti-210", {})):
        node = ProxmoxNode(name=name, ip_address="10.0.0.1", api_url=f"https://{name}:8006/api2/json",
                           username="forgerange@pve!practice",
                           password_encrypted=fernet_encrypt("s"), role="practice", practice_labs=True)
        db.add(node)
        db.flush()
        fakes[node.id] = FakeServer(name, pbs, vms)
    monkeypatch.setattr(practice_servers, "SessionLocal", Shared(db))
    monkeypatch.setattr(practice_servers, "_pve", lambda node_id: FakeClient(fakes[uuid.UUID(str(node_id))]))
    monkeypatch.setattr(practice_servers, "start_thread", lambda target, args, name: target(*args))
    practice_servers.COPY_JOBS.clear()

    look = client.get("/api/practice-servers/templates").json()
    row = next(t for t in look["templates"] if t["name"] == "practice-kali")
    assert row["where"] == {"opti-206": "here", "opti-210": "missing"}

    r = client.post("/api/practice-servers/templates/copy")
    assert r.status_code == 202
    job = client.get(f"/api/practice-servers/templates/copy/{r.json()['job_id']}").json()
    assert job["state"] == "done", job
    row = next(t for t in job["result"]["templates"] if t["name"] == "practice-kali")
    assert row["where"]["opti-210"] == "restored" and row["number"] == 9001
