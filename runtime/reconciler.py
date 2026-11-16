from __future__ import annotations

import logging
from typing import Protocol
from uuid import UUID

from runtime.proxmox_client import ProxmoxClient
from runtime.repositories.proxmox_vm_repository import ProxmoxVMRecord
from runtime.session_teardown import SessionTeardownService, TeardownUnitOfWork

LOG = logging.getLogger(__name__)


class ReconcilerProxmoxVMRepository(Protocol):
    def list_managed_for_node(self, node_id: UUID) -> list[ProxmoxVMRecord]:
        ...

    def mark_unmanaged(self, proxmox_vm_id: UUID) -> None:
        ...


class ReconcilerSessionVMAllocationRepository(Protocol):
    def get_by_proxmox_vm_id(self, proxmox_vm_id: UUID):
        ...

    def mark_destroyed(self, allocation_id: UUID) -> None:
        ...


class ReconcilerSessionRepository(Protocol):
    def get_session_by_id(self, session_id: UUID):
        ...

    def list_stale_claims(self, proxmox_node_id: UUID, staleness_threshold_s: int):
        ...


TERMINAL_SESSION_STATES = ("stopped", "error")

DEFAULT_STALE_CLAIM_THRESHOLD_S = 900  # 15 minutes


def reconcile_node(
    uow: TeardownUnitOfWork,
    proxmox_client: ProxmoxClient,
    *,
    node_hostname: str,
    node_id: UUID,
) -> dict[str, int]:
    """
    Diff DB bookkeeping against live Proxmox state for one node and clean up
    what's found. Two orphan classes, per the design doc's "self-heal after a
    crash" reconciler:

    - Phantom DB row: proxmox_vms says a VM is managed, but Proxmox no longer
      has it (destroyed out of band, or by a crash that lost the DB write).
      Fixed by correcting the bookkeeping only — no Proxmox call needed.
    - True orphan: the VM is still live on Proxmox, but its owning session is
      already terminal (stopped/error) — teardown started and was
      interrupted (the crash scenario this build exists for). Fixed by
      re-running SessionTeardownService.teardown_session, which is
      idempotent and safe to call again.

    Returns counts for observability: {"phantom_rows": n, "orphans_cleaned": n}.
    """
    live_vmids = {
        vm["vmid"] for vm in proxmox_client.list_vms(node_hostname=node_hostname)
    }

    managed_rows = uow.proxmox_vms.list_managed_for_node(node_id)

    phantom_count = 0
    orphan_sessions_seen: set[UUID] = set()

    teardown = SessionTeardownService(uow, proxmox_client)

    for row in managed_rows:
        if row.vm_id is None or row.vm_id not in live_vmids:
            LOG.info(
                "Reconciler: proxmox_vms row %s (vm_id=%s) missing from live "
                "Proxmox state; clearing DB bookkeeping",
                row.id,
                row.vm_id,
            )
            allocation = uow.session_vm_allocations.get_by_proxmox_vm_id(row.id)
            if allocation is not None:
                uow.session_vm_allocations.mark_destroyed(allocation.id)
            uow.proxmox_vms.mark_unmanaged(row.id)
            uow.commit()
            phantom_count += 1
            continue

        allocation = uow.session_vm_allocations.get_by_proxmox_vm_id(row.id)
        if allocation is None:
            continue

        session = uow.sessions.get_session_by_id(allocation.session_id)
        if session is None or session.state not in TERMINAL_SESSION_STATES:
            continue

        if allocation.session_id in orphan_sessions_seen:
            continue
        orphan_sessions_seen.add(allocation.session_id)

        LOG.info(
            "Reconciler: session %s is %s but still has live infra; "
            "re-running teardown",
            allocation.session_id,
            session.state,
        )
        teardown.teardown_session(
            allocation.session_id,
            node_hostname=node_hostname,
            terminal_state=session.state,
        )

    return {
        "phantom_rows": phantom_count,
        "orphans_cleaned": len(orphan_sessions_seen),
    }


def reclaim_stale_claims(
    uow: TeardownUnitOfWork,
    proxmox_client: ProxmoxClient,
    *,
    node_hostname: str,
    node_id: UUID,
    staleness_threshold_s: int = DEFAULT_STALE_CLAIM_THRESHOLD_S,
) -> dict[str, int]:
    """
    A worker that claims a queued session (moves it queued -> starting) and
    then dies before finishing leaves that session stuck 'starting' forever —
    it never reaches provision()'s own failure handling, so nothing tears it
    down and it never frees its capacity slot, deadlocking the queue behind
    it. This finds claims older than staleness_threshold_s and fails them via
    the same idempotent SessionTeardownService used everywhere else in this
    arc (safe even if zero VMs were ever cloned).

    No auto-retry: a reclaimed session ends in 'error'. A fresh
    POST /api/sessions is a new, explicit queue entry — silently retrying a
    systematically-broken claim risks a silent infinite-failure loop.
    """
    stale = uow.sessions.list_stale_claims(node_id, staleness_threshold_s)

    teardown = SessionTeardownService(uow, proxmox_client)
    for session in stale:
        LOG.info(
            "Reconciler: session %s claimed at least %ss ago and still "
            "'starting'; reclaiming as error",
            session.id,
            staleness_threshold_s,
        )
        teardown.teardown_session(
            session.id,
            node_hostname=node_hostname,
            terminal_state="error",
        )

    return {"reclaimed": len(stale)}
