from __future__ import annotations

from types import SimpleNamespace
from uuid import uuid4

import pytest

from runtime.session_provisioner import (
    LinkedCloneUnsupportedError,
    SessionProvisioner,
)
from runtime.tests.fakes import FakeProxmoxClient, FakeUnitOfWork


def _template(vmid, *, storage="local-lvm", is_template=True):
    return {
        "vmid": vmid,
        "name": f"tmpl-{vmid}",
        "template": 1 if is_template else 0,
        "config": {"scsi0": f"{storage}:vm-{vmid}-disk-0,size=32G"},
    }


def _fake_allocation(*, session_id=None, bridge_name="vmbr101"):
    return SimpleNamespace(
        session_id=session_id or uuid4(),
        proxmox_node_id=uuid4(),
        network_bridge=SimpleNamespace(name=bridge_name),
    )


def _planned_vms():
    return [
        {
            "role": "participant",
            "template_name": "participant-tmpl",
            "vm_name": "sess-participant",
            "assigned_ip": "10.0.0.10",
            "hostname": "sess-participant",
            "netmask": "255.255.255.0",
            "gateway": "10.0.0.1",
            "kind": "participant",
        },
        {
            "role": "sensor",
            "template_name": "sensor-tmpl",
            "vm_name": "sess-sensor",
            "assigned_ip": None,
            "hostname": "sess-sensor",
            "netmask": None,
            "gateway": None,
            "kind": "sensor",
        },
    ]


def _run_clone_loop(provisioner, allocation):
    results = []
    start_queue = []
    allocation_ids_by_role = {}
    agent_ip_fallbacks = []
    provisioner._clone_and_configure_vms(
        allocation=allocation,
        node_hostname="pve-test",
        planned_vms=_planned_vms(),
        results=results,
        start_queue=start_queue,
        allocation_ids_by_role=allocation_ids_by_role,
        agent_ip_fallbacks=agent_ip_fallbacks,
    )
    return results, start_queue, allocation_ids_by_role, agent_ip_fallbacks


def test_default_clone_is_linked():
    proxmox = FakeProxmoxClient(
        templates={
            "participant-tmpl": _template(1),
            "sensor-tmpl": _template(2),
        },
    )
    uow = FakeUnitOfWork()
    provisioner = SessionProvisioner(uow=uow, proxmox_client=proxmox)

    _run_clone_loop(provisioner, _fake_allocation())

    assert len(proxmox.clone_calls) == 2
    assert all(call["full"] is False for call in proxmox.clone_calls)


def test_full_clone_true_skips_preflight_and_passes_full():
    proxmox = FakeProxmoxClient(
        templates={
            "participant-tmpl": _template(1, storage="local-dir"),
            "sensor-tmpl": _template(2, storage="local-dir"),
        },
        storages=[{"storage": "local-dir", "type": "dir"}],
    )
    uow = FakeUnitOfWork()
    provisioner = SessionProvisioner(uow=uow, proxmox_client=proxmox, full_clone=True)

    _run_clone_loop(provisioner, _fake_allocation())

    assert len(proxmox.clone_calls) == 2
    assert all(call["full"] is True for call in proxmox.clone_calls)


def test_preflight_rejects_incompatible_storage():
    template = _template(1, storage="local-dir")
    proxmox = FakeProxmoxClient(
        templates={"participant-tmpl": template},
        storages=[{"storage": "local-dir", "type": "dir"}],
    )
    uow = FakeUnitOfWork()
    provisioner = SessionProvisioner(uow=uow, proxmox_client=proxmox)

    with pytest.raises(LinkedCloneUnsupportedError, match="does not support linked clones"):
        provisioner._preflight_linked_clone(
            template, config=template["config"], node_hostname="pve-test"
        )


def test_preflight_rejects_non_template_source():
    proxmox = FakeProxmoxClient()
    uow = FakeUnitOfWork()
    provisioner = SessionProvisioner(uow=uow, proxmox_client=proxmox)

    template = _template(1, is_template=False)

    with pytest.raises(LinkedCloneUnsupportedError, match="not marked as a Proxmox template"):
        provisioner._preflight_linked_clone(
            template, config=template["config"], node_hostname="pve-test"
        )


def test_per_vm_commit_happens_incrementally():
    proxmox = FakeProxmoxClient(
        templates={
            "participant-tmpl": _template(1),
            "sensor-tmpl": _template(2),
        },
    )
    uow = FakeUnitOfWork()
    provisioner = SessionProvisioner(uow=uow, proxmox_client=proxmox)

    _run_clone_loop(provisioner, _fake_allocation())

    # Two commits per planned VM (2 VMs): one right after the clone's DB rows
    # are created, one after configuration completes — never a single commit
    # batched at the end of the whole loop.
    assert uow.commit_count == 4


def test_clone_protection_is_cleared_not_inherited():
    proxmox = FakeProxmoxClient(
        templates={
            "participant-tmpl": _template(1),
            "sensor-tmpl": _template(2),
        },
    )
    uow = FakeUnitOfWork()
    provisioner = SessionProvisioner(uow=uow, proxmox_client=proxmox)

    _run_clone_loop(provisioner, _fake_allocation())

    # Every cloned VM ends up unprotected...
    assert all(protected is False for protected in proxmox.protection.values())
    # ...and set_vm_protection was actually called to get it there (clone_vm
    # seeds new clones as protected=True, simulating template inheritance).
    assert len(proxmox.protection_calls) == 2
    assert all(call["protected"] is False for call in proxmox.protection_calls)

    # Templates themselves (vmid 1, 2) are never the target of a protection
    # change — only newly cloned vmids (>= 1000, the fake's next_vmid_start).
    template_vmids = {1, 2}
    for call in proxmox.protection_calls:
        assert call["vmid"] not in template_vmids
