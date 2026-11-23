# Host view and bridge pool for a node, against a faked Proxmox. Registering a
# bridge only adds a row to the session pool; it never changes the server.

from uuid import uuid4

import pytest
from sqlalchemy import text

from app.models.enums import RoleType
from app.routes import infrastructure

from .helpers import make_bridge, make_node, make_org, make_user
from .test_proxmox_live import RESOURCES

NETWORK = [
    {"iface": "enp3s0", "type": "eth", "active": 1},
    {"iface": "vmbr0", "type": "bridge", "active": 1, "address": "10.0.0.9",
     "cidr": "10.0.0.9/24", "gateway": "10.0.0.1", "bridge_ports": "enp3s0"},
    {"iface": "vmbr1_p01", "type": "bridge", "active": 1, "bridge_ports": ""},
    {"iface": "privLab", "type": "bridge", "active": 1, "bridge_ports": ""},
    {"iface": "spare", "type": "bridge", "active": 1, "bridge_ports": ""},
]
CONFIGS = {
    104: {"net0": "virtio=AA:BB:CC:DD:EE:01,bridge=privLab"},
    200: {},
    300: {"net0": "name=eth0,bridge=vmbr0,ip=dhcp"},
}
STATUS = {
    "uptime": 3600, "cpu": 0.125, "cpuinfo": {"cpus": 32, "model": "Test CPU"},
    "memory": {"total": 100, "used": 40, "available": 55},
    "loadavg": ["0.62", "0.29", "0.16"], "pveversion": "pve-manager/9.1.5/abc",
    "kversion": "Linux 6.17.9-1-pve",
}
STORAGE = [
    {"storage": "local", "type": "dir", "content": "iso,vztmpl,backup",
     "active": 1, "used": 10, "total": 100},
    {"storage": "local-lvm", "type": "lvmthin", "content": "rootdir,images",
     "active": 1, "used": 300, "total": 3800},
]


class FakeClient:
    def __init__(self, *, fail_config_for=None, error=None):
        self.fail_config_for, self.error = fail_config_for, error

    def _chk(self):
        if self.error:
            raise self.error

    def discover_node_hostname(self):
        self._chk()
        return "pve18"

    def node_status(self, **_):
        self._chk()
        return STATUS

    def list_node_storage(self, **_):
        self._chk()
        return STORAGE

    def list_node_networks(self, **_):
        self._chk()
        return NETWORK

    def list_guests(self):
        self._chk()
        return RESOURCES

    def guest_config(self, vmid, guest_type, **_):
        if vmid == self.fail_config_for:
            raise RuntimeError("config unreadable")
        return CONFIGS[vmid]


@pytest.fixture
def fake(monkeypatch):
    def install(**kw):
        monkeypatch.setattr(infrastructure, "make_proxmox_client", lambda nid: FakeClient(**kw))

    install()
    return install


def _mark(db, node, vmid, purpose="development"):
    db.execute(
        text("INSERT INTO forgerange.proxmox_guest_marks"
             " (node_id, vmid, purpose, name_when_marked) VALUES (:n, :v, :p, 'x')"),
        {"n": node, "v": vmid, "p": purpose},
    )


def _bridges(client, node):
    res = client.get(f"/api/infrastructure/nodes/{node}/bridges")
    assert res.status_code == 200, res.text
    return res.json(), {b["name"]: b for b in res.json()["bridges"]}


# --- host ----------------------------------------------------------------------

def test_host_reports_real_numbers_and_the_configured_capacity(client, db, fake):
    node = make_node(db)
    res = client.get(f"/api/infrastructure/nodes/{node}/host")
    assert res.status_code == 200, res.text
    h = res.json()
    assert h["name"] == "pve18" and h["cpus"] == 32 and h["cpu_pct"] == 12.5
    assert (h["mem_used"], h["mem_available"], h["mem_total"]) == (40, 55, 100)
    assert h["load"] == [0.62, 0.29, 0.16]
    assert h["pve_version"] == "pve-manager/9.1.5/abc" and h["uptime_s"] == 3600
    assert {s["name"]: s["total"] for s in h["storage"]} == {"local": 100, "local-lvm": 3800}
    assert h["configured_capacity"] == 6  # the node's hand-set max_concurrent_sessions


def test_host_unreachable_is_502_and_unknown_node_404(client, db, fake):
    node = make_node(db)
    fake(error=RuntimeError("refused"))
    assert client.get(f"/api/infrastructure/nodes/{node}/host").status_code == 502
    assert client.get(f"/api/infrastructure/nodes/{uuid4()}/host").status_code == 404


# --- bridges: what is on the server ---------------------------------------------

def test_bridges_show_pool_status_attachments_and_what_may_be_added(client, db, fake):
    node = make_node(db)
    make_bridge(db, node, "vmbr1_p01")
    make_bridge(db, node, "gone")  # in the pool, not on the server
    _mark(db, node, 104)

    body, b = _bridges(client, node)
    assert "enp3s0" not in b  # not a bridge

    assert b["vmbr0"]["management"] is True and b["vmbr0"]["registrable"] is False
    assert [a["vmid"] for a in b["vmbr0"]["attached"]] == [300]

    assert b["vmbr1_p01"]["in_pool"] is True and b["vmbr1_p01"]["registrable"] is False

    assert b["privLab"]["registrable"] is False
    assert b["privLab"]["attached"][0]["purpose"] == "development"
    assert "fr-abc-participant-01" in b["privLab"]["reason"]

    assert b["spare"]["registrable"] is True and b["spare"]["attached"] == []

    assert [m["name"] for m in body["missing_on_server"]] == ["gone"]


def test_an_unreadable_guest_config_fails_closed(client, db, fake):
    node = make_node(db)
    fake(fail_config_for=300)
    body, b = _bridges(client, node)
    assert body["attachments_verified"] is False
    assert all(x["registrable"] is False for x in b.values())


# --- bridges: registering -------------------------------------------------------

def _register(client, node, name):
    return client.post(f"/api/infrastructure/nodes/{node}/bridges", json={"name": name})


def _pool(db, node):
    return {r.name: r.state for r in db.execute(
        text("SELECT name, state FROM forgerange.network_bridges WHERE proxmox_node_id = :n"),
        {"n": node})}


def test_registering_a_free_bridge_adds_it_available(client, db, fake):
    node = make_node(db)
    res = _register(client, node, "spare")
    assert res.status_code == 201, res.text
    assert _pool(db, node) == {"spare": "available"}


@pytest.mark.parametrize("name, why", [("vmbr0", "management"), ("privLab", "fr-abc")])
def test_registering_a_forbidden_bridge_is_refused(client, db, fake, name, why):
    node = make_node(db)
    _mark(db, node, 104)
    res = _register(client, node, name)
    assert res.status_code == 409, res.text
    assert why in res.json()["detail"]
    assert _pool(db, node) == {}


def test_registering_twice_or_a_missing_bridge(client, db, fake):
    node = make_node(db)
    assert _register(client, node, "spare").status_code == 201
    assert _register(client, node, "spare").status_code == 409
    assert _register(client, node, "nope").status_code == 404


def test_registering_fails_closed_when_attachments_cannot_be_read(client, db, fake):
    node = make_node(db)
    fake(fail_config_for=300)
    assert _register(client, node, "spare").status_code == 502
    assert _pool(db, node) == {}


# --- bridges: removing from the pool --------------------------------------------

def test_removing_an_available_bridge_from_the_pool(client, db, fake):
    node = make_node(db)
    b = make_bridge(db, node, "spare")
    assert client.delete(f"/api/infrastructure/bridges/{b}").status_code == 200
    assert _pool(db, node) == {}


def test_an_allocated_bridge_cannot_be_removed_and_unknown_is_404(client, db, fake):
    node = make_node(db)
    b = make_bridge(db, node, "held", state="allocated")
    assert client.delete(f"/api/infrastructure/bridges/{b}").status_code == 409
    assert client.delete(f"/api/infrastructure/bridges/{uuid4()}").status_code == 404


@pytest.mark.parametrize("role", [RoleType.admin, RoleType.instructor, RoleType.player])
def test_other_roles_are_refused(role, auth_as, db, client, fake):
    org = make_org(db)
    db.commit()
    auth_as(make_user(role, org_id=org.id))
    nid = uuid4()
    assert client.get(f"/api/infrastructure/nodes/{nid}/host").status_code == 403
    assert client.get(f"/api/infrastructure/nodes/{nid}/bridges").status_code == 403
    assert _register(client, nid, "spare").status_code == 403
    assert client.delete(f"/api/infrastructure/bridges/{uuid4()}").status_code == 403


def test_an_available_pool_bridge_with_guests_still_attached_is_flagged(
    client, db, fake, monkeypatch
):
    # Leftovers from an ended session: the pool says free, the server says not.
    from . import test_host_and_bridges as me

    monkeypatch.setitem(me.CONFIGS, 104, {"net0": "virtio=AA:BB:CC:DD:EE:02,bridge=vmbr1_p01"})
    node = make_node(db)
    make_bridge(db, node, "vmbr1_p01")  # state available
    _, b = _bridges(client, node)
    assert "fr-abc-participant-01" in b["vmbr1_p01"]["warning"]
    assert b["spare"]["warning"] is None and b["privLab"]["warning"] is None


def test_a_template_that_only_references_the_bridge_is_not_a_leftover(
    client, db, fake, monkeypatch
):
    # Templates never run; their NIC config just names a bridge. VM 200 is a template.
    from . import test_host_and_bridges as me

    monkeypatch.setitem(me.CONFIGS, 200, {"net0": "virtio=AA:BB:CC:DD:EE:02,bridge=vmbr1_p01"})
    node = make_node(db)
    make_bridge(db, node, "vmbr1_p01")
    _, b = _bridges(client, node)
    assert b["vmbr1_p01"]["warning"] is None
    assert [(a["vmid"], a["template"]) for a in b["vmbr1_p01"]["attached"]] == [(200, True)]


def test_an_allocated_bridge_with_guests_is_normal(client, db, fake, monkeypatch):
    from . import test_host_and_bridges as me

    monkeypatch.setitem(me.CONFIGS, 104, {"net0": "virtio=AA:BB:CC:DD:EE:02,bridge=vmbr1_p01"})
    node = make_node(db)
    make_bridge(db, node, "vmbr1_p01", state="allocated")
    _, b = _bridges(client, node)
    assert b["vmbr1_p01"]["warning"] is None
