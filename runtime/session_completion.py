from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Literal, Protocol
from uuid import UUID

from runtime.evidence.engine import EvidenceSink, translate_and_emit
from runtime.proxmox_client import ProxmoxClient
from runtime.session_teardown import SessionTeardownService, TeardownUnitOfWork
from runtime.traffic_mirror import TrafficMirrorManager

LOG = logging.getLogger(__name__)

CompletedBy = Literal["participant", "instructor", "timeout"]


class SessionEventRepository(Protocol):
    def record_event(
        self,
        session_id: UUID,
        event_type: str,
        *,
        actor_type: str | None = None,
        metadata: dict | None = None,
    ) -> None:
        ...


class CompletionUnitOfWork(TeardownUnitOfWork, Protocol):
    session_events: SessionEventRepository


class SessionNotFoundError(Exception):
    pass


def complete_session(
    uow: CompletionUnitOfWork,
    proxmox_client: ProxmoxClient,
    *,
    session_id: UUID,
    completed_by: CompletedBy,
    node_hostname: str,
    sink: EvidenceSink,
    response: str | None = None,
    anchor_id: UUID | None = None,
    mirror_manager: TrafficMirrorManager | None = None,
) -> None:
    """
    Ends a session: records the marked_done event, captures the player's
    response as evidence (never compared to anything), pulls this
    participant's scoped Zeek evidence, then tears down — in that order,
    via teardown_session's evidence_pull hook so capture-before-destroy is
    structural, not a matter of call order in this function.
    """
    session = uow.sessions.get_session_by_id(session_id)
    if session is None:
        raise SessionNotFoundError(f"Session {session_id} not found")

    uow.session_events.record_event(
        session_id, "marked_done", actor_type=completed_by
    )
    uow.commit()

    sensor_vmid, participant_ip = _resolve_pull_context(uow, session_id)

    def _pull_evidence() -> None:
        if response is not None:
            translate_and_emit(
                source_name="player_response",
                proxmox_client=None,
                direct_value=response,
                participant_id=session.participant_id,
                experience_id=session.experience_id,
                session_id=session_id,
                anchor_id=anchor_id,
                sink=sink,
            )

        if sensor_vmid is not None:
            window_start = session.started_at or session.created_at
            translate_and_emit(
                source_name="zeek_conn",
                proxmox_client=proxmox_client,
                sensor_vmid=sensor_vmid,
                node_hostname=node_hostname,
                participant_id=session.participant_id,
                experience_id=session.experience_id,
                session_id=session_id,
                sink=sink,
                time_window=(window_start, datetime.now(timezone.utc)),
                participant_ip=participant_ip,
            )
        else:
            LOG.info(
                "No sensor VM resolved for session %s; skipping Zeek evidence pull",
                session_id,
            )

    teardown = SessionTeardownService(
        uow, proxmox_client, mirror_manager=mirror_manager
    )
    teardown.teardown_session(
        session_id,
        node_hostname=node_hostname,
        evidence_pull=_pull_evidence,
    )


def _resolve_pull_context(
    uow: CompletionUnitOfWork,
    session_id: UUID,
) -> tuple[int | None, str | None]:
    """
    Resolve this session's sensor vmid and participant IP the same way
    SessionTeardownService does internally — walk session_vm_allocations,
    resolve each via proxmox_vms.

    Honest limitation: participant_ip scoping is only as good as the
    participant's static IP actually landing on the guest (the previous
    pass's cloud-init/agent-fallback fix, not yet confirmed on a live run).
    If it didn't take, this IP won't match any observed traffic and
    participant-scoped filtering will simply emit nothing for that
    dimension — time-window scoping still applies regardless.
    """
    sensor_vmid: int | None = None
    participant_ip: str | None = None

    for allocation in uow.session_vm_allocations.list_for_session(session_id):
        if allocation.role == "sensor":
            proxmox_vm = uow.proxmox_vms.get_by_id(allocation.proxmox_vm_id)
            if proxmox_vm is not None:
                sensor_vmid = proxmox_vm.vm_id
        elif allocation.role == "participant":
            participant_ip = allocation.assigned_ip

    return sensor_vmid, participant_ip
