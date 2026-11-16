from __future__ import annotations

from uuid import uuid4

from runtime.session_teardown import SessionTeardownService
from runtime.tests.fakes import (
    FakeProxmoxClient,
    FakeTrafficMirrorManager,
    FakeUnitOfWork,
)


def _seed_vm(uow, proxmox, *, node_id, role, vm_id):
    proxmox_vm = uow.proxmox_vms.create_managed_vm(
        node_id=node_id,
        vm_id=vm_id,
        vm_type="qemu",
        name=f"{role}-vm",
        hostname=f"{role}-vm",
        role=role,
        assigned_ip=None,
        power_state="running",
    )
    session_id = uuid4()
    proxmox.live_vmids.add(vm_id)
    return proxmox_vm


def _seed_session_with_vms(uow, proxmox, *, node_id, roles_and_vmids):
    session = uow.sessions.seed(state="running", proxmox_node_id=node_id)

    allocations = []
    for role, vm_id in roles_and_vmids:
        proxmox_vm = _seed_vm(uow, proxmox, node_id=node_id, role=role, vm_id=vm_id)
        allocation = uow.session_vm_allocations.create_planned_vm(
            session_id=session.id,
            proxmox_vm_id=proxmox_vm.id,
            role=role,
            template_name=f"{role}-tmpl",
            bridge_name="vmbr101",
            assigned_ip=None,
            hostname=f"{role}-vm",
        )
        allocations.append(allocation)

    return session, allocations


def test_teardown_destroys_removes_mirrors_frees_bridge_marks_terminal():
    uow = FakeUnitOfWork()
    proxmox = FakeProxmoxClient()
    node_id = uuid4()

    session, allocations = _seed_session_with_vms(
        uow,
        proxmox,
        node_id=node_id,
        roles_and_vmids=[("participant", 100), ("target", 101), ("sensor", 102)],
    )

    mirror = FakeTrafficMirrorManager()
    service = SessionTeardownService(uow, proxmox, mirror_manager=mirror)

    service.teardown_session(session.id, node_hostname="pve-test")

    # All 3 VMs destroyed with purge.
    destroyed_vmids = {call["vmid"] for call in proxmox.destroy_calls}
    assert destroyed_vmids == {100, 101, 102}
    assert all(call["purge"] for call in proxmox.destroy_calls)

    # Mirrors removed once, with the right roles.
    assert len(mirror.removed_calls) == 1
    assert mirror.removed_calls[0]["participant_vmid"] == 100
    assert mirror.removed_calls[0]["sensor_vmid"] == 102
    assert mirror.removed_calls[0]["target_vmids"] == [101]

    # Bridge freed.
    assert uow.network_bridges.released_for_session == [session.id]

    # Everything marked terminal.
    for allocation in allocations:
        assert uow.session_vm_allocations.rows[allocation.id].provision_state == "destroyed"
    for allocation in allocations:
        proxmox_vm = uow.proxmox_vms.rows[allocation.proxmox_vm_id]
        assert proxmox_vm.is_managed is False
        assert proxmox_vm.power_state == "destroyed"
    assert uow.sessions.rows[session.id].state == "stopped"


def test_teardown_uses_error_terminal_state():
    uow = FakeUnitOfWork()
    proxmox = FakeProxmoxClient()
    node_id = uuid4()

    session, _ = _seed_session_with_vms(
        uow,
        proxmox,
        node_id=node_id,
        roles_and_vmids=[("participant", 200)],
    )

    service = SessionTeardownService(uow, proxmox, mirror_manager=FakeTrafficMirrorManager())
    service.teardown_session(session.id, node_hostname="pve-test", terminal_state="error")

    assert uow.sessions.rows[session.id].state == "error"


def test_teardown_skips_destroy_for_vmid_already_gone():
    uow = FakeUnitOfWork()
    proxmox = FakeProxmoxClient()
    node_id = uuid4()

    session, allocations = _seed_session_with_vms(
        uow,
        proxmox,
        node_id=node_id,
        roles_and_vmids=[("participant", 300)],
    )

    # Simulate the VM already being gone from Proxmox (destroyed out of band,
    # or a prior teardown_session call already removed it).
    proxmox.live_vmids.discard(300)

    service = SessionTeardownService(uow, proxmox, mirror_manager=FakeTrafficMirrorManager())
    service.teardown_session(session.id, node_hostname="pve-test")

    assert proxmox.destroy_calls == []
    # DB bookkeeping is still cleaned up even though nothing needed destroying.
    assert uow.session_vm_allocations.rows[allocations[0].id].provision_state == "destroyed"
    assert uow.sessions.rows[session.id].state == "stopped"


def test_default_mirror_manager_uses_client_ssh_host_not_a_literal():
    uow = FakeUnitOfWork()
    proxmox = FakeProxmoxClient(ssh_host="10.13.13.5")

    service = SessionTeardownService(uow, proxmox)

    assert service.mirror_manager.proxmox_host == "10.13.13.5"


def test_teardown_clears_protection_before_destroying():
    uow = FakeUnitOfWork()
    proxmox = FakeProxmoxClient()
    node_id = uuid4()

    session, allocations = _seed_session_with_vms(
        uow,
        proxmox,
        node_id=node_id,
        roles_and_vmids=[("participant", 800)],
    )
    # Simulate a clone that still inherited protection from its template
    # (FakeProxmoxClient.destroy_vm raises if a vmid is still marked
    # protected, so this test fails loudly if teardown doesn't clear it
    # first).
    proxmox.protection[800] = True

    service = SessionTeardownService(uow, proxmox, mirror_manager=FakeTrafficMirrorManager())
    service.teardown_session(session.id, node_hostname="pve-test")

    assert proxmox.destroy_calls == [{"vmid": 800, "purge": True}]
    assert proxmox.protection[800] is False
    assert {"vmid": 800, "protected": False} in proxmox.protection_calls


def test_teardown_skips_mirror_removal_when_partial():
    uow = FakeUnitOfWork()
    proxmox = FakeProxmoxClient()
    node_id = uuid4()

    # Only a participant VM exists (e.g. failure happened before the sensor
    # was ever cloned) — mirror removal needs both participant and sensor.
    session, _ = _seed_session_with_vms(
        uow,
        proxmox,
        node_id=node_id,
        roles_and_vmids=[("participant", 400)],
    )

    mirror = FakeTrafficMirrorManager()
    service = SessionTeardownService(uow, proxmox, mirror_manager=mirror)
    service.teardown_session(session.id, node_hostname="pve-test")

    assert mirror.removed_calls == []
    assert proxmox.destroy_calls == [{"vmid": 400, "purge": True}]
