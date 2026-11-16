from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import uuid4

from runtime.reconciler import reclaim_stale_claims, reconcile_node
from runtime.tests.fakes import (
    FakeProxmoxClient,
    FakeTrafficMirrorManager,
    FakeUnitOfWork,
)


def test_reconciler_clears_phantom_db_row_without_destroying():
    uow = FakeUnitOfWork()
    proxmox = FakeProxmoxClient()
    node_id = uuid4()

    # DB says this VM is managed, but Proxmox has no record of it (destroyed
    # out of band, or a crash lost the DB write for a real destroy).
    proxmox_vm = uow.proxmox_vms.create_managed_vm(
        node_id=node_id,
        vm_id=500,
        vm_type="qemu",
        name="phantom-vm",
        hostname="phantom-vm",
        role="target",
        assigned_ip=None,
        power_state="running",
    )
    session = uow.sessions.seed(state="running", proxmox_node_id=node_id)
    allocation = uow.session_vm_allocations.create_planned_vm(
        session_id=session.id,
        proxmox_vm_id=proxmox_vm.id,
        role="target",
        template_name="target-tmpl",
        bridge_name="vmbr101",
        assigned_ip=None,
        hostname="phantom-vm",
    )

    # proxmox.live_vmids is empty -> 500 is not live.

    result = reconcile_node(
        uow, proxmox, node_hostname="pve-test", node_id=node_id
    )

    assert result == {"phantom_rows": 1, "orphans_cleaned": 0}
    assert proxmox.destroy_calls == []
    assert uow.proxmox_vms.rows[proxmox_vm.id].is_managed is False
    assert uow.session_vm_allocations.rows[allocation.id].provision_state == "destroyed"


def test_reconciler_tears_down_true_orphan():
    uow = FakeUnitOfWork()
    proxmox = FakeProxmoxClient()
    node_id = uuid4()

    # Session already ended, but its VM is still live on Proxmox (a crash
    # interrupted teardown before it got to destroy_vm).
    session = uow.sessions.seed(state="stopped", proxmox_node_id=node_id)
    proxmox_vm = uow.proxmox_vms.create_managed_vm(
        node_id=node_id,
        vm_id=600,
        vm_type="qemu",
        name="orphan-vm",
        hostname="orphan-vm",
        role="participant",
        assigned_ip=None,
        power_state="running",
    )
    uow.session_vm_allocations.create_planned_vm(
        session_id=session.id,
        proxmox_vm_id=proxmox_vm.id,
        role="participant",
        template_name="participant-tmpl",
        bridge_name="vmbr101",
        assigned_ip=None,
        hostname="orphan-vm",
    )
    proxmox.live_vmids.add(600)

    result = reconcile_node(
        uow, proxmox, node_hostname="pve-test", node_id=node_id
    )

    assert result == {"phantom_rows": 0, "orphans_cleaned": 1}
    assert proxmox.destroy_calls == [{"vmid": 600, "purge": True}]
    assert uow.proxmox_vms.rows[proxmox_vm.id].is_managed is False
    # teardown_session preserves the session's own terminal state (was
    # already "stopped") rather than forcing it to "error".
    assert uow.sessions.rows[session.id].state == "stopped"


def test_reconciler_ignores_live_vm_with_active_session():
    uow = FakeUnitOfWork()
    proxmox = FakeProxmoxClient()
    node_id = uuid4()

    session = uow.sessions.seed(state="running", proxmox_node_id=node_id)
    proxmox_vm = uow.proxmox_vms.create_managed_vm(
        node_id=node_id,
        vm_id=700,
        vm_type="qemu",
        name="active-vm",
        hostname="active-vm",
        role="participant",
        assigned_ip=None,
        power_state="running",
    )
    uow.session_vm_allocations.create_planned_vm(
        session_id=session.id,
        proxmox_vm_id=proxmox_vm.id,
        role="participant",
        template_name="participant-tmpl",
        bridge_name="vmbr101",
        assigned_ip=None,
        hostname="active-vm",
    )
    proxmox.live_vmids.add(700)

    result = reconcile_node(
        uow, proxmox, node_hostname="pve-test", node_id=node_id
    )

    assert result == {"phantom_rows": 0, "orphans_cleaned": 0}
    assert proxmox.destroy_calls == []
    assert uow.proxmox_vms.rows[proxmox_vm.id].is_managed is True


def test_reclaim_stale_claims_fails_a_claim_past_the_threshold():
    uow = FakeUnitOfWork()
    proxmox = FakeProxmoxClient()
    node_id = uuid4()

    # A worker claimed this session (queued -> starting) then died before
    # cloning anything at all — no proxmox_vms/session_vm_allocations rows
    # exist for it, matching a crash right after the claim.
    stale = uow.sessions.seed(state="starting", proxmox_node_id=node_id)
    uow.sessions.claimed_at[stale.id] = datetime.now(timezone.utc) - timedelta(seconds=1000)

    result = reclaim_stale_claims(
        uow,
        proxmox,
        node_hostname="pve-test",
        node_id=node_id,
        staleness_threshold_s=900,
    )

    assert result == {"reclaimed": 1}
    assert uow.sessions.rows[stale.id].state == "error"


def test_reclaim_stale_claims_leaves_a_fresh_claim_alone():
    uow = FakeUnitOfWork()
    proxmox = FakeProxmoxClient()
    node_id = uuid4()

    fresh = uow.sessions.seed(state="starting", proxmox_node_id=node_id)
    uow.sessions.claimed_at[fresh.id] = datetime.now(timezone.utc) - timedelta(seconds=30)

    result = reclaim_stale_claims(
        uow,
        proxmox,
        node_hostname="pve-test",
        node_id=node_id,
        staleness_threshold_s=900,
    )

    assert result == {"reclaimed": 0}
    assert uow.sessions.rows[fresh.id].state == "starting"


def test_reclaim_stale_claims_ignores_unclaimed_starting_session():
    # A 'starting' row with no claimed_at recorded at all shouldn't be
    # touched — the fake's claimed_at dict models the DB's nullable
    # queue_claimed_at column, and list_stale_claims (real and fake) only
    # considers rows where it's set.
    uow = FakeUnitOfWork()
    proxmox = FakeProxmoxClient()
    node_id = uuid4()

    session = uow.sessions.seed(state="starting", proxmox_node_id=node_id)

    result = reclaim_stale_claims(
        uow,
        proxmox,
        node_hostname="pve-test",
        node_id=node_id,
        staleness_threshold_s=900,
    )

    assert result == {"reclaimed": 0}
    assert uow.sessions.rows[session.id].state == "starting"
