# Live inventory: what Proxmox itself reports for a node, split into guests
# and templates, each marked with whether ForgeRange has a provisioning record
# for it. The client is faked; no network.

from uuid import uuid4

import pytest

from app.models.enums import RoleType
from app.routes import infrastructure

from .helpers import make_node, make_org, make_user, make_vm

RESOURCES = [
    {"id": "qemu/104", "type": "qemu", "vmid": 104, "name": "fr-abc-participant-01",
     "node": "pve18", "status": "running", "template": 0, "cpu": 0.02,
     "maxcpu": 2, "mem": 1_000_000_000, "maxmem": 2_000_000_000,
     "uptime": 3600, "tags": "forgerange"},
    {"id": "qemu/200", "type": "qemu", "vmid": 200, "name": "kali-base",
     "node": "pve18", "status": "stopped", "template": 1, "maxcpu": 2,
     "maxmem": 4_000_000_000},
    {"id": "lxc/300", "type": "lxc", "vmid": 300, "name": "scratch-ct",
     "node": "pve18", "status": "stopped", "template": 0, "maxcpu": 1,
     "maxmem": 512_000_000},
    {"id": "storage/pve18/local", "type": "storage", "node": "pve18"},
]


class FakeClient:
    def __init__(self, resources=None, error=None):
        self._r, self._e = resources, error

    def list_guests(self):
        if self._e:
            raise self._e
        return self._r


@pytest.fixture
def fake_proxmox(monkeypatch):
    def install(**kw):
        monkeypatch.setattr(
            infrastructure, "make_proxmox_client", lambda node_id: FakeClient(**kw)
        )
    return install


def test_live_splits_guests_and_templates_and_marks_recorded(client, db, fake_proxmox):
    node = make_node(db)
    make_vm(db, node, vm_id=104, name="fr-abc-participant-01")
    make_vm(db, node, vm_id=300, name="an-old-vm-that-had-this-id")
    fake_proxmox(resources=RESOURCES)

    res = client.get(f"/api/infrastructure/nodes/{node}/live")
    assert res.status_code == 200, res.text
    body = res.json()

    assert {g["vmid"] for g in body["guests"]} == {104, 300}
    assert [t["vmid"] for t in body["templates"]] == [200]

    g = {x["vmid"]: x for x in body["guests"]}
    assert g[104]["status"] == "running"
    assert g[104]["recorded"] is True
    # Same id, different name: an old record, not this VM.
    assert g[300]["recorded"] is False
    assert g[300]["type"] == "lxc"
    assert body["templates"][0]["recorded"] is False


def test_unreachable_proxmox_is_a_502_with_the_reason(client, db, fake_proxmox):
    node = make_node(db)
    fake_proxmox(error=RuntimeError("connection refused"))
    res = client.get(f"/api/infrastructure/nodes/{node}/live")
    assert res.status_code == 502, res.text
    assert "connection refused" in res.json()["detail"]


def test_unknown_node_is_404(client, fake_proxmox):
    fake_proxmox(resources=[])
    assert client.get(f"/api/infrastructure/nodes/{uuid4()}/live").status_code == 404


@pytest.mark.parametrize(
    "role",
    [RoleType.admin, RoleType.instructor, RoleType.player, RoleType.observer],
)
def test_other_roles_are_refused(role, auth_as, db, client, fake_proxmox):
    org = make_org(db)
    db.commit()
    auth_as(make_user(role, org_id=org.id))
    fake_proxmox(resources=[])
    assert client.get(f"/api/infrastructure/nodes/{uuid4()}/live").status_code == 403


# --- stale records: provisioning records that match nothing on the server ---

def test_stale_records_are_those_with_no_live_guest_of_that_id_and_name(
    client, db, fake_proxmox
):
    node = make_node(db)
    live = make_vm(db, node, vm_id=104, name="fr-abc-participant-01")  # matches
    reused = make_vm(db, node, vm_id=300, name="an-old-vm-that-had-this-id")
    gone = make_vm(db, node, vm_id=555, name="fr-dead")
    dup = make_vm(db, node, vm_id=555, name="fr-dead")  # duplicate of a dead one
    fake_proxmox(resources=RESOURCES)

    res = client.get(f"/api/infrastructure/nodes/{node}/stale-records")
    assert res.status_code == 200, res.text
    body = res.json()

    assert {str(x) for x in body["record_ids"]} == {
        str(reused), str(gone), str(dup)
    }
    assert str(live) not in body["record_ids"]
    assert body["guests_checked"] == 3  # 2 guests + 1 template, storage ignored


def test_only_records_on_the_asked_node_are_considered(client, db, fake_proxmox):
    a = make_node(db, "a")
    b = make_node(db, "b")
    other = make_vm(db, b, vm_id=555, name="fr-dead")
    fake_proxmox(resources=RESOURCES)

    body = client.get(f"/api/infrastructure/nodes/{a}/stale-records").json()
    assert str(other) not in body["record_ids"]


def test_stale_check_fails_closed_when_proxmox_is_unreachable(
    client, db, fake_proxmox
):
    # Never report everything as stale just because the server did not answer.
    node = make_node(db)
    make_vm(db, node, vm_id=555, name="fr-dead")
    fake_proxmox(error=RuntimeError("connection refused"))

    res = client.get(f"/api/infrastructure/nodes/{node}/stale-records")
    assert res.status_code == 502, res.text


def test_stale_records_unknown_node_is_404_and_other_roles_403(
    client, db, auth_as, fake_proxmox
):
    fake_proxmox(resources=[])
    assert client.get(
        f"/api/infrastructure/nodes/{uuid4()}/stale-records"
    ).status_code == 404

    org = make_org(db)
    db.commit()
    auth_as(make_user(RoleType.admin, org_id=org.id))
    assert client.get(
        f"/api/infrastructure/nodes/{uuid4()}/stale-records"
    ).status_code == 403
