"""Shared in-memory fakes for runtime/ tests.

None of these touch a real database or Proxmox API — they exist so
runtime/session_provisioner.py, session_teardown.py, and reconciler.py can be
exercised without a live environment.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timezone
from types import SimpleNamespace
from uuid import UUID, uuid4

from runtime.repositories.proxmox_vm_repository import ProxmoxVMRecord
from runtime.repositories.session_vm_allocation_repository import (
    SessionVMAllocationRecord,
)
from runtime.session_allocator import AllocationConflictError, ExperienceSessionRecord


def _now() -> datetime:
    return datetime.now(timezone.utc)


class FakeProxmoxClient:
    """
    templates: name -> {"vmid": int, "template": 1|0, "config": {...}}
    storages: list of {"storage": str, "type": str}
    live_vmids: vmids FakeProxmoxClient reports as still present via list_vms.
                Populated automatically as clone_vm/start_vm are called;
                destroy_vm removes from it.
    """

    def __init__(
        self,
        *,
        templates=None,
        storages=None,
        next_vmid_start=1000,
        fail_clone_after: int | None = None,
        ssh_host: str = "10.0.0.50",
        guest_interfaces: dict[int, list[dict]] | None = None,
        file_reads: dict[tuple[int, str], dict] | None = None,
    ):
        self.templates = templates or {}
        self.storages = storages if storages is not None else [
            {"storage": "local-lvm", "type": "lvmthin"},
        ]
        self._next_vmid = next_vmid_start
        self.clone_calls: list[dict] = []
        self.destroy_calls: list[dict] = []
        self.live_vmids: set[int] = set()
        self.fail_clone_after = fail_clone_after
        self.ssh_host = ssh_host

        # vmid -> protected. clone_vm seeds new clones as protected=True,
        # simulating inheriting `protection` from a protected template.
        self.protection: dict[int, bool] = {}
        self.protection_calls: list[dict] = []

        self.guest_interfaces = guest_interfaces or {}
        self.guest_exec_calls: list[dict] = []
        self._next_pid = 1
        self.file_reads = file_reads or {}

    def find_vm_by_name(self, name, *, node_hostname=None):
        return self.templates[name]

    def discover_node_hostname(self) -> str:
        return "pve-test"

    def get_vm_config(self, vmid, *, node_hostname=None):
        for t in self.templates.values():
            if t["vmid"] == vmid:
                return t["config"]
        return {}

    def list_node_storage(self, *, node_hostname=None):
        return self.storages

    def clone_vm(self, *, template_vmid, new_name, node_hostname=None, full, **kwargs):
        if (
            self.fail_clone_after is not None
            and len(self.clone_calls) >= self.fail_clone_after
        ):
            raise RuntimeError("simulated clone failure")

        self.clone_calls.append(
            {"template_vmid": template_vmid, "new_name": new_name, "full": full}
        )
        vmid = self._next_vmid
        self._next_vmid += 1
        self.live_vmids.add(vmid)
        self.protection[vmid] = True
        return vmid

    def start_vm(self, vmid, *, node_hostname=None, wait=False, timeout_s=120):
        pass

    def set_vm_net_bridge(self, vmid, *, bridge_name, nic, node_hostname=None):
        pass

    def set_vm_cloudinit_ipconfig(self, vmid, **kwargs):
        pass

    def set_vm_protection(self, vmid, *, protected, node_hostname=None):
        self.protection_calls.append({"vmid": vmid, "protected": protected})
        self.protection[vmid] = protected

    def list_vms(self, *, node_hostname=None):
        return [{"vmid": vmid} for vmid in sorted(self.live_vmids)]

    def destroy_vm(
        self,
        vmid,
        *,
        node_hostname=None,
        purge=True,
        destroy_unreferenced_disks=True,
        wait=True,
        timeout_s=180,
    ):
        if self.protection.get(vmid):
            raise RuntimeError(f"VM {vmid} is protected, cannot destroy")
        self.destroy_calls.append({"vmid": vmid, "purge": purge})
        self.live_vmids.discard(vmid)

    def get_guest_network_interfaces(self, vmid, *, node_hostname=None):
        return self.guest_interfaces.get(vmid, [])

    def wait_for_guest_agent(self, vmid, *, node_hostname=None, **kwargs):
        return self.get_guest_network_interfaces(vmid, node_hostname=node_hostname)

    def guest_exec(self, vmid, command, *, node_hostname=None):
        pid = self._next_pid
        self._next_pid += 1
        self.guest_exec_calls.append({"vmid": vmid, "command": command, "pid": pid})
        return pid

    def guest_exec_status(self, vmid, pid, *, node_hostname=None):
        return {"exited": 1, "exitcode": 0}

    def wait_for_guest_exec(self, vmid, pid, *, node_hostname=None, **kwargs):
        return self.guest_exec_status(vmid, pid, node_hostname=node_hostname)

    def guest_file_read(self, vmid, path, *, node_hostname=None):
        fixture = self.file_reads.get((vmid, path))
        if fixture is None:
            raise RuntimeError(f"No file-read fixture for vmid={vmid} path={path}")
        if fixture.get("truncated"):
            raise RuntimeError(
                f"Guest file {path} on VM {vmid} exceeds the agent's 16 MiB "
                "file-read cap and was truncated"
            )
        return fixture["content"]


class FakeEvidenceSink:
    def __init__(self):
        self.emitted: list[dict] = []

    def emit(self, statement: dict) -> None:
        self.emitted.append(statement)


class FakeTrafficMirrorManager:
    def __init__(self):
        self.removed_calls: list[dict] = []

    def remove_session_mirrors(
        self,
        *,
        participant_vmid,
        target_vmids,
        sensor_vmid,
        participant_nic_index=0,
        target_nic_index=0,
        sensor_nic_index=1,
    ):
        self.removed_calls.append(
            {
                "participant_vmid": participant_vmid,
                "target_vmids": list(target_vmids),
                "sensor_vmid": sensor_vmid,
            }
        )
        return []


class FakeSessionVMAllocationRepository:
    def __init__(self):
        self.rows: dict[UUID, SessionVMAllocationRecord] = {}

    def create_planned_vm(
        self,
        *,
        session_id,
        proxmox_vm_id,
        role,
        template_name,
        bridge_name,
        assigned_ip,
        hostname,
    ):
        row = SessionVMAllocationRecord(
            id=uuid4(),
            session_id=session_id,
            proxmox_vm_id=proxmox_vm_id,
            role=role,
            template_name=template_name,
            bridge_name=bridge_name,
            assigned_ip=assigned_ip,
            hostname=hostname,
            provision_state="planned",
            created_at=_now(),
            updated_at=_now(),
        )
        self.rows[row.id] = row
        return row

    def get_by_id(self, allocation_id):
        return self.rows.get(allocation_id)

    def list_for_session(self, session_id):
        return [r for r in self.rows.values() if r.session_id == session_id]

    def get_by_session_and_role(self, session_id, role):
        return [
            r
            for r in self.rows.values()
            if r.session_id == session_id and r.role == role
        ]

    def get_by_proxmox_vm_id(self, proxmox_vm_id):
        for r in self.rows.values():
            if r.proxmox_vm_id == proxmox_vm_id:
                return r
        return None

    def _set_state(self, allocation_id, state):
        self.rows[allocation_id] = replace(
            self.rows[allocation_id], provision_state=state
        )

    def mark_cloning(self, allocation_id):
        self._set_state(allocation_id, "cloning")

    def mark_configured(self, allocation_id):
        self._set_state(allocation_id, "configured")

    def mark_starting(self, allocation_id):
        self._set_state(allocation_id, "starting")

    def mark_running(self, allocation_id):
        self._set_state(allocation_id, "running")

    def mark_stopping(self, allocation_id):
        self._set_state(allocation_id, "stopping")

    def mark_stopped(self, allocation_id):
        self._set_state(allocation_id, "stopped")

    def mark_destroyed(self, allocation_id):
        self._set_state(allocation_id, "destroyed")

    def mark_error(self, allocation_id):
        self._set_state(allocation_id, "error")

    def update_runtime_network(self, allocation_id, *, assigned_ip=None, hostname=None):
        row = self.rows[allocation_id]
        self.rows[allocation_id] = replace(
            row,
            assigned_ip=assigned_ip or row.assigned_ip,
            hostname=hostname or row.hostname,
        )


class FakeProxmoxVMRepository:
    def __init__(self):
        self.rows: dict[UUID, ProxmoxVMRecord] = {}

    def create_managed_vm(
        self,
        *,
        node_id,
        vm_id,
        vm_type,
        name,
        hostname,
        role,
        assigned_ip,
        power_state=None,
    ):
        row = ProxmoxVMRecord(
            id=uuid4(),
            node_id=node_id,
            vm_id=vm_id,
            ct_id=None,
            vm_type=vm_type,
            name=name,
            hostname=hostname,
            role=role,
            power_state=power_state,
            is_managed=True,
            created_at=_now(),
            updated_at=_now(),
        )
        self.rows[row.id] = row
        return row

    def get_by_id(self, proxmox_vm_id):
        return self.rows.get(proxmox_vm_id)

    def get_by_node_and_vm_id(self, *, node_id, vm_id):
        for r in self.rows.values():
            if r.node_id == node_id and r.vm_id == vm_id:
                return r
        return None

    def list_managed_for_node(self, node_id):
        return [
            r for r in self.rows.values() if r.node_id == node_id and r.is_managed
        ]

    def update_power_state(self, proxmox_vm_id, power_state):
        row = self.rows[proxmox_vm_id]
        self.rows[proxmox_vm_id] = replace(row, power_state=power_state)

    def mark_unmanaged(self, proxmox_vm_id):
        row = self.rows[proxmox_vm_id]
        self.rows[proxmox_vm_id] = replace(
            row, is_managed=False, power_state="destroyed"
        )


class FakeSessionRepository:
    DEFAULT_MAX_CONCURRENT = 6

    def __init__(self):
        self.rows: dict[UUID, ExperienceSessionRecord] = {}
        # Not a field on ExperienceSessionRecord (that's a DB-only column) —
        # tracked here so list_stale_claims has something to check.
        self.claimed_at: dict[UUID, datetime] = {}
        self.max_concurrent_by_node: dict[UUID, int] = {}
        # session id -> the framing snapshot recorded at start (migration 013)
        self.framing: dict[UUID, dict] = {}

    def get_framing(self, session_id):
        return self.framing.get(session_id)

    def seed(
        self,
        *,
        session_id=None,
        experience_id=None,
        participant_id=None,
        state="running",
        proxmox_node_id=None,
        started_at=None,
        created_at=None,
    ):
        session_id = session_id or uuid4()
        row = ExperienceSessionRecord(
            id=session_id,
            experience_id=experience_id or uuid4(),
            participant_id=participant_id or uuid4(),
            state=state,
            proxmox_node_id=proxmox_node_id or uuid4(),
            created_at=created_at or _now(),
            started_at=started_at,
        )
        self.rows[session_id] = row
        return row

    def get_session_by_id(self, session_id):
        return self.rows.get(session_id)

    def get_active_session_for_participant(self, participant_id):
        active = [
            r
            for r in self.rows.values()
            if r.participant_id == participant_id
            and r.state in ("queued", "starting", "running", "stopping")
        ]
        active.sort(key=lambda r: r.created_at, reverse=True)
        return active[0] if active else None

    def _set_state(self, session_id, state):
        self.rows[session_id] = replace(self.rows[session_id], state=state)

    def mark_running(self, session_id):
        self._set_state(session_id, "running")

    def mark_stopped(self, session_id):
        self._set_state(session_id, "stopped")

    def mark_error(self, session_id):
        self._set_state(session_id, "error")

    def create_starting_session(self, *, experience_id, participant_id, proxmox_node_id):
        existing = self.get_active_session_for_participant(participant_id)
        if existing is not None:
            raise AllocationConflictError(
                f"Participant {participant_id} already has an active session"
            )
        session_id = uuid4()
        row = ExperienceSessionRecord(
            id=session_id,
            experience_id=experience_id,
            participant_id=participant_id,
            state="starting",
            proxmox_node_id=proxmox_node_id,
            created_at=_now(),
            started_at=None,
        )
        self.rows[session_id] = row
        return row

    def create_queued_session(self, *, experience_id, participant_id, proxmox_node_id):
        existing = self.get_active_session_for_participant(participant_id)
        if existing is not None:
            raise AllocationConflictError(
                f"Participant {participant_id} already has an active session"
            )
        session_id = uuid4()
        row = ExperienceSessionRecord(
            id=session_id,
            experience_id=experience_id,
            participant_id=participant_id,
            state="queued",
            proxmox_node_id=proxmox_node_id,
            created_at=_now(),
            started_at=None,
        )
        self.rows[session_id] = row
        return row

    def claim_next_queued(self, proxmox_node_id):
        cap = self.max_concurrent_by_node.get(proxmox_node_id, self.DEFAULT_MAX_CONCURRENT)
        active_count = sum(
            1
            for r in self.rows.values()
            if r.proxmox_node_id == proxmox_node_id
            and r.state in ("starting", "running", "stopping")
        )
        if active_count >= cap:
            return None

        candidates = sorted(
            (
                r
                for r in self.rows.values()
                if r.proxmox_node_id == proxmox_node_id and r.state == "queued"
            ),
            key=lambda r: r.created_at,
        )
        if not candidates:
            return None

        claimed = candidates[0]
        updated = replace(claimed, state="starting")
        self.rows[claimed.id] = updated
        self.claimed_at[claimed.id] = _now()
        return updated

    def count_ahead_in_queue(self, proxmox_node_id, created_at):
        return sum(
            1
            for r in self.rows.values()
            if r.proxmox_node_id == proxmox_node_id
            and r.state == "queued"
            and r.created_at < created_at
        )

    def list_stale_claims(self, proxmox_node_id, staleness_threshold_s):
        now = _now()
        stale = []
        for row in self.rows.values():
            if row.proxmox_node_id != proxmox_node_id or row.state != "starting":
                continue
            claimed_at = self.claimed_at.get(row.id)
            if claimed_at is None:
                continue
            if (now - claimed_at).total_seconds() >= staleness_threshold_s:
                stale.append(row)
        stale.sort(key=lambda r: self.claimed_at[r.id])
        return stale


class FakeNetworkBridgeRepository:
    def __init__(self):
        self.released_for_session: list[UUID] = []

    def release_bridge_for_session(self, session_id):
        self.released_for_session.append(session_id)
        return 1


# Mirrors forgerange.session_events_event_type_check (migration 014). The real
# table rejects any other value, so the fake must too, or code that writes an
# unlisted event type passes every fake-backed test and fails in production.
# A DB-backed test (app/tests/anchors) keeps this list in step with the database.
DB_EVENT_TYPES = frozenset({
    "started", "provisioned", "marked_done", "stopped", "error",
    "guest_ready", "guest_not_ready", "transform_applied",
    "transform_failed", "framing_applied",
})


class FakeSessionEventRepository:
    def __init__(self):
        self.events: list[dict] = []

    def record_event(self, session_id, event_type, *, actor_type=None, metadata=None):
        if event_type not in DB_EVENT_TYPES:
            raise ValueError(f"event_type {event_type!r} violates session_events_event_type_check")
        record = {
            "id": uuid4(),
            "session_id": session_id,
            "event_type": event_type,
            "actor_type": actor_type,
            "occurred_at": datetime.now(timezone.utc),
            "metadata_json": metadata,
        }
        self.events.append(record)
        return SimpleNamespace(**record)

    def list_for_session(self, session_id):
        return [
            SimpleNamespace(**e) for e in self.events if e["session_id"] == session_id
        ]


class FakeUnitOfWork:
    def __init__(self):
        self.sessions = FakeSessionRepository()
        self.network_bridges = FakeNetworkBridgeRepository()
        self.session_vm_allocations = FakeSessionVMAllocationRepository()
        self.proxmox_vms = FakeProxmoxVMRepository()
        self.session_events = FakeSessionEventRepository()
        self.commit_count = 0
        self.rollback_count = 0

    def commit(self):
        self.commit_count += 1

    def rollback(self):
        self.rollback_count += 1

    def close(self):
        pass

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        if exc_type is not None:
            self.rollback()
        self.close()
