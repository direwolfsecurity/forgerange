from __future__ import annotations

from datetime import datetime
from uuid import uuid4

import pytest

from runtime.session_allocator import (
    AllocatedSensor,
    AllocatedVM,
    ReservedNetworkBridge,
    SessionAllocation,
)
from runtime.session_provisioner import SessionProvisioner
from runtime.tests.fakes import FakeProxmoxClient, FakeUnitOfWork


def _template(vmid, *, storage="local-lvm"):
    return {
        "vmid": vmid,
        "name": f"tmpl-{vmid}",
        "template": 1,
        "config": {"scsi0": f"{storage}:vm-{vmid}-disk-0,size=32G"},
    }


def _allocation(session_id):
    return SessionAllocation(
        session_id=session_id,
        experience_id=uuid4(),
        participant_id=uuid4(),
        proxmox_node_id=uuid4(),
        allocated_at=datetime.now(),
        network_bridge=ReservedNetworkBridge(
            id=uuid4(), proxmox_node_id=uuid4(), name="vmbr101"
        ),
        segment_name="seg-1",
        network_cidr="10.0.0.0/24",
        gateway="10.0.0.1",
        participant=AllocatedVM(
            role="participant",
            template_name="participant-tmpl",
            new_name="sess-participant",
            static_ip="10.0.0.10",
            hostname="sess-participant",
            netmask="255.255.255.0",
            gateway="10.0.0.1",
            reset_policy=False,
        ),
        targets=[
            AllocatedVM(
                role="target",
                template_name="target-tmpl",
                new_name="sess-target",
                static_ip="10.0.0.20",
                hostname="sess-target",
                netmask="255.255.255.0",
                gateway="10.0.0.1",
                reset_policy=False,
            )
        ],
        sensor=AllocatedSensor(
            template_name="sensor-tmpl",
            interface="eth1",
            attach_on_start=True,
            management_dhcp=True,
        ),
    )


def test_mid_loop_clone_failure_leaves_zero_orphans():
    """
    3 planned VMs (participant, target, sensor). The 2nd clone_vm call (the
    target) fails. The provisioner should:
    - have durably recorded the participant's VM before the failure (thanks
      to the per-VM commit fix)
    - tear down that already-cloned participant VM on the way out, rather
      than leaving it orphaned with no DB record or a stray Proxmox VM
    - mark the session errored
    """
    proxmox = FakeProxmoxClient(
        templates={
            "participant-tmpl": _template(1),
            "target-tmpl": _template(2),
            "sensor-tmpl": _template(3),
        },
        fail_clone_after=1,
    )
    uow = FakeUnitOfWork()
    allocation = _allocation(session_id=uuid4())
    uow.sessions.seed(session_id=allocation.session_id, state="running")

    provisioner = SessionProvisioner(uow=uow, proxmox_client=proxmox)

    with pytest.raises(RuntimeError, match="simulated clone failure"):
        provisioner.provision(allocation)

    # Exactly one VM (the participant) was cloned before the failure.
    assert len(proxmox.clone_calls) == 1

    # It was torn down: destroyed on Proxmox, and its DB rows marked
    # destroyed rather than left in a non-terminal state or erased entirely.
    assert len(proxmox.destroy_calls) == 1

    allocations = uow.session_vm_allocations.list_for_session(allocation.session_id)
    assert len(allocations) == 1
    assert allocations[0].provision_state == "destroyed"

    proxmox_vm = uow.proxmox_vms.get_by_id(allocations[0].proxmox_vm_id)
    assert proxmox_vm.is_managed is False
    assert proxmox_vm.power_state == "destroyed"

    assert uow.sessions.rows[allocation.session_id].state == "error"
