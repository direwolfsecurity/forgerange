from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import uuid4

from runtime.evidence.engine import EXT_EVIDENCE_DATA
from runtime.session_completion import complete_session
from runtime.tests.fakes import (
    FakeEvidenceSink,
    FakeProxmoxClient,
    FakeTrafficMirrorManager,
    FakeUnitOfWork,
)

CONN_LOG_FIXTURE = (
    "#fields\tts\tuid\tid.orig_h\tid.orig_p\tid.resp_h\tid.resp_p\tproto\tservice\t"
    "duration\torig_bytes\tresp_bytes\tconn_state\n"
    "{ts}\tCHhAvVGS1DHFjwGM9\t10.13.13.10\t53214\t10.13.13.50\t2222\t"
    "tcp\tssh\t0.523\t120\t340\tSF\n"
)

SENSOR_PATH = "/opt/zeek/logs/current/conn.log"


class RecordingSink:
    """Wraps FakeEvidenceSink and appends to a shared call_order list."""

    def __init__(self, inner: FakeEvidenceSink, call_order: list[str]):
        self.inner = inner
        self.call_order = call_order

    def emit(self, statement: dict) -> None:
        self.call_order.append("emit")
        self.inner.emit(statement)


class RecordingProxmoxClient(FakeProxmoxClient):
    def __init__(self, *, call_order: list[str], **kwargs):
        super().__init__(**kwargs)
        self.call_order = call_order

    def destroy_vm(self, vmid, **kwargs):
        self.call_order.append("destroy")
        return super().destroy_vm(vmid, **kwargs)


def _seed_full_session(uow, proxmox, *, node_id, started_at):
    session = uow.sessions.seed(
        state="running", proxmox_node_id=node_id, started_at=started_at
    )

    sensor_vmid = 108
    participant_vmid = 104

    participant_vm = uow.proxmox_vms.create_managed_vm(
        node_id=node_id,
        vm_id=participant_vmid,
        vm_type="qemu",
        name="participant-vm",
        hostname="participant-vm",
        role="participant",
        assigned_ip="10.13.13.10",
        power_state="running",
    )
    uow.session_vm_allocations.create_planned_vm(
        session_id=session.id,
        proxmox_vm_id=participant_vm.id,
        role="participant",
        template_name="participant-tmpl",
        bridge_name="vmbr101",
        assigned_ip="10.13.13.10",
        hostname="participant-vm",
    )

    sensor_vm = uow.proxmox_vms.create_managed_vm(
        node_id=node_id,
        vm_id=sensor_vmid,
        vm_type="qemu",
        name="sensor-vm",
        hostname="sensor-vm",
        role="sensor",
        assigned_ip=None,
        power_state="running",
    )
    uow.session_vm_allocations.create_planned_vm(
        session_id=session.id,
        proxmox_vm_id=sensor_vm.id,
        role="sensor",
        template_name="sensor-tmpl",
        bridge_name="vmbr101",
        assigned_ip=None,
        hostname="sensor-vm",
    )

    proxmox.live_vmids.update({participant_vmid, sensor_vmid})

    return session, sensor_vmid, participant_vmid


def test_complete_session_records_marked_done_event():
    call_order: list[str] = []
    uow = FakeUnitOfWork()
    node_id = uuid4()
    conn_log = CONN_LOG_FIXTURE.format(ts="1751980800.000000")
    proxmox = RecordingProxmoxClient(
        call_order=call_order,
        file_reads={(108, SENSOR_PATH): {"content": conn_log}},
    )
    session, sensor_vmid, participant_vmid = _seed_full_session(
        uow, proxmox, node_id=node_id, started_at=datetime.now(timezone.utc)
    )
    sink = RecordingSink(FakeEvidenceSink(), call_order)

    complete_session(
        uow,
        proxmox,
        session_id=session.id,
        completed_by="participant",
        node_hostname="pve-test",
        mirror_manager=FakeTrafficMirrorManager(),
        sink=sink,
    )

    events = uow.session_events.list_for_session(session.id)
    assert len(events) == 1
    assert events[0].event_type == "marked_done"
    assert events[0].actor_type == "participant"


def test_complete_session_stores_response_verbatim_never_compared():
    call_order: list[str] = []
    uow = FakeUnitOfWork()
    node_id = uuid4()
    conn_log = CONN_LOG_FIXTURE.format(ts="1751980800.000000")
    proxmox = RecordingProxmoxClient(
        call_order=call_order,
        file_reads={(108, SENSOR_PATH): {"content": conn_log}},
    )
    session, sensor_vmid, participant_vmid = _seed_full_session(
        uow, proxmox, node_id=node_id, started_at=datetime.now(timezone.utc)
    )
    inner_sink = FakeEvidenceSink()
    sink = RecordingSink(inner_sink, call_order)

    response_text = "  The Answer Is 42 \t(with weird Casing)  "

    complete_session(
        uow,
        proxmox,
        session_id=session.id,
        completed_by="participant",
        node_hostname="pve-test",
        mirror_manager=FakeTrafficMirrorManager(),
        sink=sink,
        response=response_text,
    )

    response_statements = [
        s
        for s in inner_sink.emitted
        if s["verb"]["id"] == "https://w3id.org/xapi/forgerange/verbs/responded"
    ]
    assert len(response_statements) == 1
    stored = response_statements[0]["context"]["extensions"][EXT_EVIDENCE_DATA]
    assert stored["response_text"] == response_text  # byte-for-byte, not normalized


def test_complete_session_pulls_evidence_before_teardown_destroys():
    call_order: list[str] = []
    uow = FakeUnitOfWork()
    node_id = uuid4()
    conn_log = CONN_LOG_FIXTURE.format(ts="1751980800.000000")
    proxmox = RecordingProxmoxClient(
        call_order=call_order,
        file_reads={(108, SENSOR_PATH): {"content": conn_log}},
    )
    session, sensor_vmid, participant_vmid = _seed_full_session(
        uow, proxmox, node_id=node_id, started_at=datetime.now(timezone.utc)
    )
    sink = RecordingSink(FakeEvidenceSink(), call_order)

    complete_session(
        uow,
        proxmox,
        session_id=session.id,
        completed_by="participant",
        node_hostname="pve-test",
        mirror_manager=FakeTrafficMirrorManager(),
        sink=sink,
        response="some response",
    )

    assert "emit" in call_order
    assert "destroy" in call_order
    assert call_order.index("emit") < call_order.index("destroy")

    # Teardown still completed successfully.
    assert {participant_vmid, sensor_vmid} <= {
        call["vmid"] for call in proxmox.destroy_calls
    }
    assert uow.sessions.rows[session.id].state == "stopped"


def test_complete_session_zeek_pull_is_time_and_ip_scoped():
    call_order: list[str] = []
    uow = FakeUnitOfWork()
    node_id = uuid4()

    started_at = datetime.now(timezone.utc) - timedelta(minutes=5)
    # A conn.log row with a timestamp from before the session started —
    # must not be attributed to this session even though the source_ip matches.
    stale_ts = (started_at - timedelta(hours=1)).timestamp()
    conn_log = CONN_LOG_FIXTURE.format(ts=f"{stale_ts:.6f}")

    proxmox = RecordingProxmoxClient(
        call_order=call_order,
        file_reads={(108, SENSOR_PATH): {"content": conn_log}},
    )
    session, sensor_vmid, participant_vmid = _seed_full_session(
        uow, proxmox, node_id=node_id, started_at=started_at
    )
    inner_sink = FakeEvidenceSink()
    sink = RecordingSink(inner_sink, call_order)

    complete_session(
        uow,
        proxmox,
        session_id=session.id,
        completed_by="participant",
        node_hostname="pve-test",
        mirror_manager=FakeTrafficMirrorManager(),
        sink=sink,
    )

    network_statements = [
        s
        for s in inner_sink.emitted
        if s["verb"]["id"] == "https://w3id.org/xapi/forgerange/verbs/connected"
    ]
    assert network_statements == []
