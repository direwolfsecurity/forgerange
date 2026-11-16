from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Callable, Literal, Protocol
from uuid import UUID

from runtime.proxmox_client import ProxmoxClient
from runtime.repositories.proxmox_vm_repository import ProxmoxVMRecord
from runtime.repositories.session_vm_allocation_repository import (
    SessionVMAllocationRecord,
)
from runtime.traffic_mirror import TrafficMirrorError, TrafficMirrorManager

LOG = logging.getLogger(__name__)

TerminalState = Literal["stopped", "error"]


class TeardownSessionRepository(Protocol):
    def mark_stopped(self, session_id: UUID) -> None:
        ...

    def mark_error(self, session_id: UUID) -> None:
        ...


class TeardownProxmoxVMRepository(Protocol):
    def get_by_id(self, proxmox_vm_id: UUID) -> ProxmoxVMRecord | None:
        ...

    def mark_unmanaged(self, proxmox_vm_id: UUID) -> None:
        ...


class TeardownSessionVMAllocationRepository(Protocol):
    def list_for_session(self, session_id: UUID) -> list[SessionVMAllocationRecord]:
        ...

    def mark_destroyed(self, allocation_id: UUID) -> None:
        ...


class TeardownNetworkBridgeRepository(Protocol):
    def release_bridge_for_session(self, session_id: UUID) -> int:
        ...


class TeardownUnitOfWork(Protocol):
    sessions: TeardownSessionRepository
    proxmox_vms: TeardownProxmoxVMRepository
    session_vm_allocations: TeardownSessionVMAllocationRepository
    network_bridges: TeardownNetworkBridgeRepository

    def commit(self) -> None:
        ...

    def rollback(self) -> None:
        ...


@dataclass(frozen=True)
class _ResolvedVM:
    allocation: SessionVMAllocationRecord
    proxmox_vm: ProxmoxVMRecord


class SessionTeardownService:
    """
    Destroys a session's provisioned infrastructure and marks it terminal.

    Idempotent: safe to call twice for the same session (already-destroyed
    VMs are skipped, not re-destroyed), and safe to call for a partially
    provisioned session (a role that never got created is skipped, not an
    error). This is what makes it reusable both from a failed provision and
    from the reconciler.
    """

    def __init__(
        self,
        uow: TeardownUnitOfWork,
        proxmox_client: ProxmoxClient,
        *,
        mirror_manager: TrafficMirrorManager | None = None,
    ):
        self.uow = uow
        self.proxmox = proxmox_client
        self.mirror_manager = mirror_manager or TrafficMirrorManager(
            proxmox_host=proxmox_client.ssh_host
        )

    def teardown_session(
        self,
        session_id: UUID,
        *,
        node_hostname: str,
        terminal_state: TerminalState = "stopped",
        evidence_pull: Callable[[], None] | None = None,
    ) -> None:
        allocations = self.uow.session_vm_allocations.list_for_session(session_id)

        if not allocations:
            self._mark_session_terminal(session_id, terminal_state)
            self.uow.commit()
            return

        resolved = self._resolve_vms(allocations)

        if evidence_pull is not None:
            evidence_pull()

        live_vmids = {
            vm["vmid"] for vm in self.proxmox.list_vms(node_hostname=node_hostname)
        }

        for entry in resolved:
            vm_id = entry.proxmox_vm.vm_id
            if vm_id is not None and vm_id in live_vmids:
                # Unconditional, not a check-then-act: clearing protection on
                # an already-unprotected VM is a harmless no-op, and this way
                # a stray protected VM can never quietly block teardown.
                self.proxmox.set_vm_protection(
                    vm_id,
                    protected=False,
                    node_hostname=node_hostname,
                )
                self.proxmox.destroy_vm(
                    vm_id,
                    node_hostname=node_hostname,
                    purge=True,
                )

        self._remove_mirrors(resolved)

        self.uow.network_bridges.release_bridge_for_session(session_id)

        for entry in resolved:
            self.uow.session_vm_allocations.mark_destroyed(entry.allocation.id)
            self.uow.proxmox_vms.mark_unmanaged(entry.proxmox_vm.id)

        self._mark_session_terminal(session_id, terminal_state)
        self.uow.commit()

    def _resolve_vms(
        self,
        allocations: list[SessionVMAllocationRecord],
    ) -> list[_ResolvedVM]:
        resolved = []
        for allocation in allocations:
            proxmox_vm = self.uow.proxmox_vms.get_by_id(allocation.proxmox_vm_id)
            if proxmox_vm is None:
                LOG.warning(
                    "session_vm_allocations row %s references missing proxmox_vms "
                    "row %s; skipping",
                    allocation.id,
                    allocation.proxmox_vm_id,
                )
                continue
            resolved.append(_ResolvedVM(allocation=allocation, proxmox_vm=proxmox_vm))
        return resolved

    def _remove_mirrors(self, resolved: list[_ResolvedVM]) -> None:
        by_role = {entry.allocation.role: entry.proxmox_vm.vm_id for entry in resolved}
        participant_vmid = by_role.get("participant")
        sensor_vmid = by_role.get("sensor")
        target_vmids = [
            entry.proxmox_vm.vm_id
            for entry in resolved
            if entry.allocation.role == "target" and entry.proxmox_vm.vm_id is not None
        ]

        if participant_vmid is None or sensor_vmid is None:
            LOG.info(
                "Skipping mirror removal: participant or sensor VM not present "
                "(partial provisioning)"
            )
            return

        try:
            self.mirror_manager.remove_session_mirrors(
                participant_vmid=participant_vmid,
                target_vmids=target_vmids,
                sensor_vmid=sensor_vmid,
            )
        except TrafficMirrorError:
            LOG.exception(
                "Failed to remove tc mirrors for participant_vmid=%s sensor_vmid=%s; "
                "continuing with remaining cleanup",
                participant_vmid,
                sensor_vmid,
            )

    def _mark_session_terminal(
        self,
        session_id: UUID,
        terminal_state: TerminalState,
    ) -> None:
        if terminal_state == "error":
            self.uow.sessions.mark_error(session_id)
        else:
            self.uow.sessions.mark_stopped(session_id)
