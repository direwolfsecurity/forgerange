# runtime/session_worker.py

from __future__ import annotations

import logging
import time
from typing import Any, Callable, Protocol
from uuid import UUID

from runtime.proxmox_client import ProxmoxClient
from runtime.session_allocator import SessionAllocation, SessionAllocator
from runtime.session_provisioner import SessionProvisioner
from runtime.transform_engine import TransformEngine
from runtime.uow import RuntimeUnitOfWork

LOG = logging.getLogger(__name__)


class AllocatorLike(Protocol):
    def allocate_for_existing_session(self, session_record: Any) -> SessionAllocation:
        ...


class ProvisionerLike(Protocol):
    def provision(self, allocation: SessionAllocation) -> Any:
        ...


class SessionWorker:
    """
    Provisions queued sessions at bounded concurrency (the classroom
    governor). No task-queue infra exists in this repo, so this is a plain
    poll loop, matching runtime/reconcile_node.py's standalone-script
    precedent — run_once() does one claim-and-provision cycle and is what
    tests target; run_forever() is the thin loop around it.
    """

    def __init__(
        self,
        *,
        uow_factory: Callable[[], RuntimeUnitOfWork],
        proxmox_client_factory: Callable[[], ProxmoxClient],
        node_id: UUID,
        full_clone: bool = False,
        allocator_factory: Callable[[RuntimeUnitOfWork], AllocatorLike] | None = None,
        provisioner_factory: (
            Callable[[RuntimeUnitOfWork, ProxmoxClient], ProvisionerLike] | None
        ) = None,
    ):
        self.uow_factory = uow_factory
        self.proxmox_client_factory = proxmox_client_factory
        self.node_id = node_id
        self.full_clone = full_clone
        # SessionAllocator.allocate_for_existing_session goes through
        # ConfigLoader, which does real filesystem + DB access (SessionLocal
        # directly, not through the injected uow) — untestable via fakes.
        # Injectable here so tests can substitute a fake allocator; defaults
        # to the real one for production use.
        self.allocator_factory = allocator_factory or (
            lambda uow: SessionAllocator(uow=uow, default_node_id=self.node_id)
        )
        # Similarly injectable: SessionProvisioner.provision's success path
        # goes through ZeekProvisioner/TrafficMirrorManager, which make real
        # SSH calls with no injection point of their own (unlike
        # SessionTeardownService's mirror_manager) — untestable via fakes
        # past the clone/configure stage. Defaults to the real provisioner.
        self.provisioner_factory = provisioner_factory or (
            lambda uow, proxmox: SessionProvisioner(
                uow=uow,
                proxmox_client=proxmox,
                full_clone=self.full_clone,
                # Applies each session's recorded difficulty transforms; a session
                # with no recorded framing is provisioned exactly as before.
                transform_engine=TransformEngine(),
            )
        )

    def run_once(self) -> bool:
        """
        Claim the next queued session for this node (no-op, returns False,
        if none queued or the node is at capacity) and provision it.
        Returns True iff a session was claimed (regardless of whether
        provisioning then succeeded or failed — either way the slot is
        freed, by construction: capacity counts non-terminal states, and a
        failed provision always ends in a terminal one).
        """
        with self.uow_factory() as claim_uow:
            claimed = claim_uow.sessions.claim_next_queued(self.node_id)
            claim_uow.commit()

        if claimed is None:
            return False

        uow = self.uow_factory()
        proxmox = self.proxmox_client_factory()
        try:
            try:
                allocator = self.allocator_factory(uow)
                allocation = allocator.allocate_for_existing_session(claimed)
            except Exception:
                # Failed before provision() ever ran (e.g. no bridge
                # available) — no VMs exist yet, so there's nothing for
                # SessionTeardownService to destroy. Just mark it terminal
                # and release anything that might have been reserved.
                LOG.exception(
                    "Allocation failed for queued session %s before "
                    "provisioning started",
                    claimed.id,
                )
                self._fail_before_provision(uow, claimed.id)
                return True

            provisioner = self.provisioner_factory(uow, proxmox)
            try:
                provisioner.provision(allocation)
            except Exception:
                # provision() already rolled back, tore down whatever it had
                # cloned, and marked the session 'error' internally — see
                # SessionProvisioner.provision's own except block. Nothing
                # further to do here.
                LOG.exception(
                    "Provisioning failed for session %s (self-healed via "
                    "its own teardown)",
                    claimed.id,
                )
        finally:
            uow.close()

        return True

    def _fail_before_provision(self, uow: RuntimeUnitOfWork, session_id: UUID) -> None:
        try:
            uow.rollback()
            uow.sessions.mark_error(session_id)
            uow.network_bridges.release_bridge_for_session(session_id)
            uow.commit()
        except Exception:
            LOG.exception(
                "Failed to mark session %s errored after a failed claim",
                session_id,
            )
            uow.rollback()

    def run_forever(self, *, poll_interval_s: float = 5.0, heartbeat=None) -> None:
        """`heartbeat` (runtime.heartbeat.Heartbeat), if given, reports this
        loop's progress; its own thread reports that the process is alive, so
        a long provision does not look like a dead worker."""
        from datetime import datetime, timezone

        while True:
            if heartbeat:
                heartbeat.set_detail(busy=True)
            processed = self.run_once()
            if heartbeat:
                heartbeat.set_detail(
                    busy=False, last_cycle_at=datetime.now(timezone.utc).isoformat()
                )
            if not processed:
                time.sleep(poll_interval_s)


def main() -> int:
    from runtime.allocate_session import DEFAULT_NODE_ID

    def uow_factory() -> RuntimeUnitOfWork:
        return RuntimeUnitOfWork()

    def proxmox_client_factory() -> ProxmoxClient:
        return ProxmoxClient(str(DEFAULT_NODE_ID))

    worker = SessionWorker(
        uow_factory=uow_factory,
        proxmox_client_factory=proxmox_client_factory,
        node_id=DEFAULT_NODE_ID,
    )
    from runtime.heartbeat import Heartbeat

    worker.run_forever(heartbeat=Heartbeat("session_worker").start())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
