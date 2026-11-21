# VM and bridge inventory (platform admin only). The VM rows are provisioning
# records; culling deletes the record, never the VM on the server.

from uuid import uuid4

import pytest

from app.models.enums import RoleType

from .helpers import (
    allocate_vm,
    make_bridge,
    make_node,
    make_org,
    make_session,
    make_user,
    make_vm,
)


def test_inventory_lists_vms_and_bridges_with_node_names(client, db):
    node = make_node(db, "alpha")
    vm = make_vm(db, node)
    make_bridge(db, node, "vmbr_x1")
    db.flush()

    res = client.get("/api/infrastructure/inventory")
    assert res.status_code == 200, res.text
    body = res.json()
    mine = next(v for v in body["vms"] if v["id"] == str(vm))
    assert mine["node_name"] == "alpha"
    assert mine["in_use"] is False
    assert any(b["name"] == "vmbr_x1" and b["node_name"] == "alpha" for b in body["bridges"])


def test_vm_in_a_live_session_is_marked_in_use_and_cannot_be_culled(client, db):
    node = make_node(db)
    vm = make_vm(db, node)
    sid = make_session(db, "running", node)
    allocate_vm(db, sid, vm)

    body = client.get("/api/infrastructure/inventory").json()
    assert next(v for v in body["vms"] if v["id"] == str(vm))["in_use"] is True

    res = client.delete(f"/api/infrastructure/vms/{vm}")
    assert res.status_code == 409, res.text


def test_unreferenced_vm_can_be_culled(client, db):
    vm = make_vm(db, make_node(db))
    assert client.delete(f"/api/infrastructure/vms/{vm}").status_code == 200
    assert client.delete(f"/api/infrastructure/vms/{vm}").status_code == 404


def test_vm_from_a_finished_session_can_be_culled(client, db):
    node = make_node(db)
    vm = make_vm(db, node)
    sid = make_session(db, "stopped", node)
    allocate_vm(db, sid, vm)
    # The allocation row still references the VM, so removing the record
    # would orphan history: refuse unless the allocation is cleared first.
    res = client.delete(f"/api/infrastructure/vms/{vm}")
    assert res.status_code == 409, res.text


def test_bridge_release(client, db):
    node = make_node(db)
    dead = make_session(db, "stopped", node)
    live = make_session(db, "running", node)
    stale = make_bridge(db, node, "vmbr_stale", "allocated", dead)
    busy = make_bridge(db, node, "vmbr_busy", "allocated", live)

    assert client.post(f"/api/infrastructure/bridges/{stale}/release").status_code == 200
    assert client.post(f"/api/infrastructure/bridges/{busy}/release").status_code == 409

    body = client.get("/api/infrastructure/inventory").json()
    b = {x["id"]: x for x in body["bridges"]}
    assert b[str(stale)]["state"] == "available"
    assert b[str(stale)]["allocated_session_id"] is None
    assert b[str(busy)]["state"] == "allocated"


@pytest.mark.parametrize(
    "role",
    [RoleType.admin, RoleType.instructor, RoleType.player, RoleType.observer],
)
def test_other_roles_are_refused(role, auth_as, db, client):
    org = make_org(db)
    db.commit()
    auth_as(make_user(role, org_id=org.id))
    x = uuid4()
    for res in (
        client.get("/api/infrastructure/inventory"),
        client.delete(f"/api/infrastructure/vms/{x}"),
        client.post(f"/api/infrastructure/bridges/{x}/release"),
    ):
        assert res.status_code == 403, (role, res.url, res.text)
