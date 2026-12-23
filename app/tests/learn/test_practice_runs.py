"""Practice lab runs: Play, the worker building a lab on a (fake) practice
Proxmox server, the clock, Stop, leftovers, and what a student may see."""

from datetime import datetime, timedelta, timezone
from uuid import UUID

import pytest
from sqlalchemy.orm import Session

from app.db import engine
from app.models.enums import RoleType
from app.models.learn import ContentPack
from app.models.practice import LearningStatement, PracticeRun
from app.models.proxmox_node import ProxmoxNode
from app.services.learn.packs import _refs
from app.services.practice.lab import check_lab
from app.services.practice.runs import start_run
from runtime.practice_builder import PracticeBuilder, vm_name, vmid_for
from runtime.practice_worker import PracticeWorker

from .helpers import make_org, make_user
from .test_practice_labs import lab_doc

T0 = datetime(2026, 12, 5, 13, 0, tzinfo=timezone.utc)


class FakePve:
    """Just enough of runtime.proxmox_client.ProxmoxClient for a lab."""

    def __init__(self, fail_on: str | None = None):
        self.vms = {9001: {"vmid": 9001, "name": "practice-kali", "template": 1, "status": "stopped"},
                    9002: {"vmid": 9002, "name": "practice-target", "template": 1, "status": "stopped"}}
        self.config: dict[int, dict] = {}
        self.calls: list[tuple] = []
        self.scripts: list[tuple[int, str]] = []
        self.files: dict[tuple[int, str], str] = {}
        self.fail_on = fail_on
        self._pid = 0
        self._exec: dict[int, dict] = {}

    def discover_node_hostname(self):
        return "pve-practice-1"

    def list_vms(self, *, node_hostname=None):
        return [dict(vm) for vm in self.vms.values()]

    def clone_vm(self, template_vmid, new_name, *, node_hostname=None, full=True, newid=None, pool=None,
                 wait=True, timeout_s=300):
        assert template_vmid in self.vms and self.vms[template_vmid]["template"]
        assert newid not in self.vms
        self.calls.append(("clone", template_vmid, newid, new_name, full, pool))
        self.vms[newid] = {"vmid": newid, "name": new_name, "template": 0, "status": "stopped"}
        self.config[newid] = {}
        return newid

    def set_vm_net_bridge(self, vmid, *, bridge_name, node_hostname=None, wait_after_s=0.5, **_):
        self.config[vmid]["net0"] = bridge_name

    def set_vm_cloudinit_ipconfig(self, vmid, *, ip_address, prefix, node_hostname=None, wait_after_s=0.5,
                                  nameserver=None, **_):
        self.config[vmid]["ipconfig0"] = f"ip={ip_address}/{prefix}"
        self.config[vmid]["nameserver"] = nameserver

    def start_vm(self, vmid, *, node_hostname=None, wait=False, timeout_s=120):
        if self.fail_on == "start":
            raise RuntimeError("start failed: out of memory")
        self.vms[vmid]["status"] = "running"

    def stop_vm(self, vmid, *, node_hostname=None, wait=False, timeout_s=120):
        self.vms[vmid]["status"] = "stopped"

    def destroy_vm(self, vmid, *, node_hostname=None, wait=True, **_):
        self.calls.append(("destroy", vmid))
        del self.vms[vmid]

    # guest agent
    def get_guest_network_interfaces(self, vmid, *, node_hostname=None):
        return [{"name": "lo"}]

    def guest_exec(self, vmid, command, *, node_hostname=None):
        script = command[-1]
        self.scripts.append((vmid, script))
        self._pid += 1
        out = "status: done\n" if "cloud-init status" in script else ""
        self._exec[self._pid] = {"exited": 1, "exitcode": 0, "out-data": out}
        return self._pid

    def guest_exec_status(self, vmid, pid, *, node_hostname=None):
        return self._exec[pid]

    def guest_file_write(self, vmid, path, content, *, node_hostname=None):
        self.files[(vmid, path)] = content

    def guest_file_read(self, vmid, path, *, node_hostname=None):
        return self.files[(vmid, path)]


class Shared:
    """The worker opens its own sessions; in a test they all use the test's
    session (rolled back at the end). Commits there do not end the test's
    outer transaction."""

    def __init__(self, db):
        self.db = db

    def __call__(self):
        return self

    def __enter__(self):
        return self.db

    def __exit__(self, *exc):
        return False


class Clock:
    def __init__(self):
        self.now = T0

    def __call__(self):
        return self.now


def make_node(db, **extra):
    values = dict(name="pve-practice-1", ip_address="192.0.2.206", api_url="https://192.0.2.206:8006/api2/json",
                  username="forgerange@pve!practice", password_encrypted="not-used", practice_labs=True,
                  practice_bridge_first=1001, practice_bridge_count=3, practice_max_labs=3,
                  practice_max_starting=2)
    values.update(extra)
    node = ProxmoxNode(**values)
    db.add(node)
    db.flush()
    return node


def make_lab(db, key="pop-the-box"):
    settings, tasks, errors = check_lab(lab_doc(), key, _refs)
    assert errors == []
    pack = ContentPack(pack_key=key, type="lab", title="Pop the box", version="1.0.0", level="intro", minutes=30,
                       items=tasks, settings=settings, item_count=len(tasks), source="upload")
    db.add(pack)
    db.flush()
    return pack


@pytest.fixture
def db():
    """Like the shared db fixture, but the routes' and the worker's commits
    become savepoints, so nothing a test does is left in the database."""
    connection = engine.connect()
    transaction = connection.begin()
    session = Session(bind=connection, join_transaction_mode="create_savepoint")
    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()


@pytest.fixture
def world(db, auth_as):
    # Only this test's practice servers count (rolled back at the end).
    db.query(ProxmoxNode).update({ProxmoxNode.practice_labs: False})
    db.query(PracticeRun).filter(PracticeRun.state.in_(("queued", "starting", "running", "stopping"))).update(
        {PracticeRun.state: "stopped"}, synchronize_session=False)
    org = make_org(db)
    student = make_user(db, RoleType.player, org)
    auth_as(student)
    pves: dict[UUID, FakePve] = {}
    clock = Clock()

    def pve_for(node_id):
        return pves.setdefault(node_id, FakePve())

    worker = PracticeWorker(session_factory=Shared(db), pve_factory=pve_for, now=clock, threads=1)
    return {"org": org, "student": student, "pves": pves, "clock": clock, "worker": worker}


def play(client, pack, level=1):
    return client.post(f"/api/practice/labs/{pack.id}/runs", json={"level": level})


# -- Play ------------------------------------------------------------------------


def test_play_needs_a_practice_server(client, db, world):
    pack = make_lab(db)
    r = play(client, pack)
    assert r.status_code == 503
    assert "practice server" in r.json()["detail"]


def test_the_whole_run(client, db, world):
    node = make_node(db)
    pack = make_lab(db)
    r = play(client, pack, level=2)
    assert r.status_code == 201, r.text
    run = r.json()
    assert run["state"] == "queued" and run["queue_position"] == 1 and run["level_name"] == "Advanced beginner"
    assert run["machines"] == [{"id": "kali", "role": "attacker", "ip": "10.13.13.10"},
                               {"id": "target", "role": "target", "ip": "10.13.13.50"}]
    # Nothing secret in what the student gets back.
    for secret in ("plan", "flags", "vmids", "node_id", "bridge", "error"):
        assert secret not in run

    # One lab at a time.
    assert play(client, pack).status_code == 409

    world["worker"].run_once(wait=True)
    pve = world["pves"][node.id]
    stored = db.get(PracticeRun, UUID(run["id"]))
    assert stored.state == "running" and stored.bridge == "vmbr1001"
    assert stored.expires_at == T0 + timedelta(minutes=60)

    kali, target = vmid_for("vmbr1001", 0), vmid_for("vmbr1001", 1)
    assert (kali, target) == (110010, 110011)
    clones = [c for c in pve.calls if c[0] == "clone"]
    assert clones == [("clone", 9001, kali, "pr-1001-kali", False, "practice"),
                      ("clone", 9002, target, "pr-1001-target", False, "practice")]
    assert pve.config[kali] == {"net0": "vmbr1001", "ipconfig0": "ip=10.13.13.10/24",
                                "nameserver": "127.0.0.1"}  # no host DNS in a closed lab
    assert pve.config[target] == {"net0": "vmbr1001", "ipconfig0": "ip=10.13.13.50/24",
                                  "nameserver": "127.0.0.1"}
    assert pve.vms[kali]["status"] == pve.vms[target]["status"] == "running"

    # Setup ran on the target only: bob made, his password set through a file, the run's flag written.
    assert all(vmid == target for vmid, _ in pve.scripts)
    scripts = "\n".join(s for _, s in pve.scripts)
    assert "useradd -m -s /bin/bash bob" in scripts
    assert "chpasswd < /root/.forgerange-pw" in scripts and "sunshine" not in scripts
    flag = stored.flags["user-flag"]
    assert flag.startswith("DW{") and len(flag) == 20
    assert pve.files[(target, "/home/bob/flag.txt")] == flag + "\n"
    assert "chown bob:bob /home/bob/flag.txt && chmod 0400 /home/bob/flag.txt" in scripts

    view = client.get(f"/api/practice/runs/{run['id']}").json()
    assert view["state"] == "running" and view["console"] and view["can_extend"]
    assert flag not in str(view)
    assert client.get("/api/practice/runs/current").json()["id"] == run["id"]

    launched = db.query(LearningStatement).filter(LearningStatement.practice_run_id == stored.id).all()
    assert [s.verb.rsplit("/", 1)[1] for s in launched] == ["launched"]
    assert launched[0].object_id == "lab:pop-the-box" and launched[0].context["level"] == 2

    # Extend once.
    r = client.post(f"/api/practice/runs/{run['id']}/extend")
    assert r.status_code == 200 and r.json()["extended"] and not r.json()["can_extend"]
    assert db.get(PracticeRun, stored.id).expires_at == T0 + timedelta(minutes=90)
    assert client.post(f"/api/practice/runs/{run['id']}/extend").status_code == 409

    # Stop: the VMs go, the run ends, the bridge is free.
    world["clock"].now = T0 + timedelta(minutes=20)
    assert client.post(f"/api/practice/runs/{run['id']}/stop").json()["state"] == "stopping"
    world["worker"].run_once(wait=True)
    assert kali not in pve.vms and target not in pve.vms
    stored = db.get(PracticeRun, stored.id)
    assert stored.state == "stopped" and stored.stop_reason == "student"
    assert client.get("/api/practice/runs/current").json() is None
    ended = (db.query(LearningStatement)
             .filter(LearningStatement.practice_run_id == stored.id, LearningStatement.verb.like("%terminated")).one())
    assert ended.result == {"duration": "PT1200S", "score": {"raw": 0, "max": 30}} and ended.context["reason"] == "student"

    # And Play works again.
    assert play(client, pack).status_code == 201


def test_time_up_removes_the_lab(client, db, world):
    node = make_node(db)
    pack = make_lab(db)
    run_id = UUID(play(client, pack).json()["id"])
    world["worker"].run_once(wait=True)
    world["clock"].now = T0 + timedelta(minutes=61)
    world["worker"].run_once(wait=True)
    run = db.get(PracticeRun, run_id)
    assert run.state == "stopped" and run.stop_reason == "timeout"
    assert [vm for vm in world["pves"][node.id].vms if vm >= 100000] == []


def test_a_failed_start_cleans_up_and_tells_the_student_plainly(client, db, world, auth_as):
    node = make_node(db)
    world["pves"][node.id] = FakePve(fail_on="start")
    pack = make_lab(db)
    run_id = play(client, pack).json()["id"]
    world["worker"].run_once(wait=True)   # build fails -> stopping
    world["worker"].run_once(wait=True)   # teardown -> error
    run = db.get(PracticeRun, UUID(run_id))
    assert run.state == "error" and "out of memory" in run.error
    assert [vm for vm in world["pves"][node.id].vms if vm >= 100000] == []
    view = client.get(f"/api/practice/runs/{run_id}").json()
    assert view["failed"] and view["progress"] == "The lab could not start."
    assert "memory" not in str(view)

    # The teacher sees the real reason in Admin > Proxmox; students may not.
    assert client.get("/api/practice-servers/labs").status_code == 403
    admin = make_user(db, RoleType.super_admin, world["org"])
    auth_as(admin)
    rows = client.get("/api/practice-servers/labs").json()
    row = next(r for r in rows if r["id"] == run_id)
    assert row["failed"] and row["state"] == "error" and "out of memory" in row["error"]
    assert row["handle"] == world["student"].username and row["server"] == node.name
    assert row["bridge"] == "vmbr1001" and row["lab"] == "Pop the box"


def test_stop_while_queued_and_while_starting(client, db, world):
    make_node(db)
    pack = make_lab(db)
    run_id = play(client, pack).json()["id"]
    assert client.post(f"/api/practice/runs/{run_id}/stop").json()["state"] == "stopped"

    run_id = UUID(play(client, pack).json()["id"])
    world["worker"].claim()
    client.post(f"/api/practice/runs/{run_id}/stop")
    assert db.get(PracticeRun, run_id).state == "starting"
    world["worker"].run_once(wait=True)   # built, then straight to stopping
    world["worker"].run_once(wait=True)
    assert db.get(PracticeRun, run_id).state == "stopped"


def test_limits_bridges_and_spreading(db, world):
    a = make_node(db, name="a", practice_max_labs=2, practice_max_starting=1)
    b = make_node(db, name="b", ip_address="192.0.2.210", practice_max_labs=1)
    pack = make_lab(db)
    runs = []
    for _ in range(5):
        user = make_user(db, RoleType.player, world["org"])
        runs.append(start_run(db, user, pack, 1))
    claimed = world["worker"].claim()
    # a may boot one at a time, b holds one lab: two start now, the rest wait.
    assert len(claimed) == 2
    placed = {(r.node_id, r.bridge) for r in runs if r.state == "starting"}
    assert placed == {(a.id, "vmbr1001"), (b.id, "vmbr1001")}
    world["worker"].run_once(wait=True)    # builds both
    assert len(world["worker"].claim()) == 1   # now a can boot one more; b is full
    states = sorted(db.get(PracticeRun, r.id).state for r in runs)
    assert states.count("running") == 2 and states.count("starting") == 1 and states.count("queued") == 2
    starting = next(r for r in runs if db.get(PracticeRun, r.id).state == "starting")
    assert (starting.node_id, starting.bridge) == (a.id, "vmbr1002")


def test_worker_restart_removes_half_built_labs(client, db, world):
    node = make_node(db)
    pack = make_lab(db)
    run_id = UUID(play(client, pack).json()["id"])
    world["worker"].claim()
    pve = world["pves"].setdefault(node.id, FakePve())
    # As if a clone had finished when the worker died.
    pve.vms[110010] = {"vmid": 110010, "name": "pr-1001-kali", "template": 0, "status": "running"}
    db.get(PracticeRun, run_id).vmids = {"kali": 110010, "target": 110011}
    db.flush()
    assert world["worker"].recover_on_start() == 1
    world["worker"].run_once(wait=True)
    run = db.get(PracticeRun, run_id)
    assert run.state == "error" and run.stop_reason == "worker"
    assert 110010 not in pve.vms


def test_reconcile_removes_only_unowned_lab_vms(client, db, world):
    node = make_node(db)
    pack = make_lab(db)
    play(client, pack)
    world["worker"].run_once(wait=True)    # a lab on vmbr1001
    pve = world["pves"][node.id]
    pve.vms[110020] = {"vmid": 110020, "name": vm_name("vmbr1002", "kali"), "template": 0, "status": "running"}
    pve.vms[110030] = {"vmid": 110030, "name": "someones-vm", "template": 0, "status": "running"}
    pve.vms[120000] = {"vmid": 120000, "name": "pr-2000-kali", "template": 0, "status": "running"}
    removed = world["worker"].reconcile_node(node.id)
    assert removed == [110020]
    assert {110010, 110011, 110030, 120000} <= set(pve.vms)


def test_builder_refuses_to_clobber_a_vm_that_is_not_a_lab_vm():
    from runtime.practice_builder import LabBuild, LabBuildError
    pve = FakePve()
    pve.vms[110010] = {"vmid": 110010, "name": "important", "template": 0, "status": "running"}
    lab = LabBuild(bridge="vmbr1001", pool="practice",
                   machines=[{"id": "kali", "role": "attacker", "template": "practice-kali"},
                             {"id": "target", "role": "target", "template": "practice-target"}])
    with pytest.raises(LabBuildError, match="not a lab VM"):
        PracticeBuilder(pve, node_hostname="n").build(lab)
    assert pve.vms[110010]["name"] == "important"


def test_builder_names_a_missing_template():
    from runtime.practice_builder import LabBuild, LabBuildError
    pve = FakePve()
    del pve.vms[9002]
    lab = LabBuild(bridge="vmbr1001", pool="practice",
                   machines=[{"id": "kali", "role": "attacker", "template": "practice-kali"},
                             {"id": "target", "role": "target", "template": "practice-target"}])
    with pytest.raises(LabBuildError, match="practice-target"):
        PracticeBuilder(pve, node_hostname="n").build(lab)
    assert [c for c in pve.calls if c[0] == "clone"] == []


def test_a_password_hash_uses_chpasswd_e(db):
    from runtime.practice_builder import LabBuild
    pve = FakePve()
    lab = LabBuild(bridge="vmbr1002", pool="practice",
                   machines=[{"id": "kali", "role": "attacker", "template": "practice-kali"},
                             {"id": "target", "role": "target", "template": "practice-target"}],
                   setup=[{"machine": "target", "do": "user", "name": "bob", "password_hash": "$6$salt$abc"}])
    vmids = PracticeBuilder(pve, node_hostname="n").build(lab)
    assert vmids == {"kali": 110020, "target": 110021}
    assert any("chpasswd -e < /root/.forgerange-pw" in s for _, s in pve.scripts)


def test_a_student_sees_only_their_own_runs(client, db, world, auth_as):
    make_node(db)
    pack = make_lab(db)
    run_id = play(client, pack).json()["id"]
    other = make_user(db, RoleType.player, world["org"])
    auth_as(other)
    assert client.get(f"/api/practice/runs/{run_id}").status_code == 404
    assert client.post(f"/api/practice/runs/{run_id}/stop").status_code == 404
    assert client.get("/api/practice/runs/current").json() is None


def test_a_server_without_the_templates_gets_no_labs(client, db, world, auth_as):
    """A practice server added but not given its templates yet must not fail
    the students sent to it: labs go to the servers that can build them."""
    ready = make_node(db, name="pve-ready", practice_max_labs=1)
    bare = make_node(db, name="pve-bare", ip_address="192.0.2.210", api_url="https://192.0.2.210:8006/api2/json")
    world["pves"][bare.id] = FakePve()
    world["pves"][bare.id].vms = {}
    pack = make_lab(db)

    first = play(client, pack).json()["id"]
    world["worker"].run_once(wait=True)
    run = db.get(PracticeRun, UUID(first))
    assert run.state == "running" and run.node_id == ready.id

    # The ready server is full, the bare one is empty: the next student waits, not fails.
    other = make_user(db, RoleType.player, world["org"])
    auth_as(other)
    second = play(client, pack).json()["id"]
    world["worker"].run_once(wait=True)
    assert db.get(PracticeRun, UUID(second)).state == "queued"
    assert world["pves"][bare.id].calls == []

    # Once the templates are restored there (and the minute is up), it gets labs.
    world["pves"][bare.id] = FakePve()
    world["worker"]._templates.clear()
    world["worker"].run_once(wait=True)
    run = db.get(PracticeRun, UUID(second))
    assert run.state == "running" and run.node_id == bare.id
