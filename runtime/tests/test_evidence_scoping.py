from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import uuid4

from runtime.evidence.engine import EXT_EVIDENCE_DATA, translate_and_emit
from runtime.tests.fakes import FakeEvidenceSink, FakeProxmoxClient

CONN_LOG_FIXTURE = (
    "#fields\tts\tuid\tid.orig_h\tid.orig_p\tid.resp_h\tid.resp_p\tproto\tservice\t"
    "duration\torig_bytes\tresp_bytes\tconn_state\n"
    "1751980800.000000\tCHhAvVGS1DHFjwGM9\t10.13.13.10\t53214\t10.13.13.50\t2222\t"
    "tcp\tssh\t0.523\t120\t340\tSF\n"
    "1751980900.000000\tCXWv9L2CYZgFqRzYSg\t10.13.13.10\t53215\t10.13.13.50\t80\t"
    "tcp\thttp\t0.045\t80\t512\tSF\n"
)

SENSOR_PATH = "/opt/zeek/logs/current/conn.log"


def _epoch(seconds: float) -> datetime:
    return datetime.fromtimestamp(seconds, tz=timezone.utc)


def test_time_window_scoping_keeps_only_in_window_record():
    sensor_vmid = 108
    proxmox = FakeProxmoxClient(
        file_reads={(sensor_vmid, SENSOR_PATH): {"content": CONN_LOG_FIXTURE}}
    )
    sink = FakeEvidenceSink()

    statements = translate_and_emit(
        source_name="zeek_conn",
        proxmox_client=proxmox,
        sensor_vmid=sensor_vmid,
        node_hostname="pve-test",
        participant_id=uuid4(),
        experience_id=uuid4(),
        session_id=uuid4(),
        sink=sink,
        time_window=(_epoch(1751980790), _epoch(1751980810)),
    )

    assert len(statements) == 1
    assert statements[0]["object"]["id"] == "forgerange://network/10.13.13.50:2222"


def test_participant_ip_scoping_skips_other_source_ip():
    sensor_vmid = 108
    proxmox = FakeProxmoxClient(
        file_reads={(sensor_vmid, SENSOR_PATH): {"content": CONN_LOG_FIXTURE}}
    )
    sink = FakeEvidenceSink()

    statements = translate_and_emit(
        source_name="zeek_conn",
        proxmox_client=proxmox,
        sensor_vmid=sensor_vmid,
        node_hostname="pve-test",
        participant_id=uuid4(),
        experience_id=uuid4(),
        session_id=uuid4(),
        sink=sink,
        participant_ip="10.99.99.99",
    )

    assert statements == []
    assert sink.emitted == []


def test_participant_ip_scoping_keeps_matching_source_ip():
    sensor_vmid = 108
    proxmox = FakeProxmoxClient(
        file_reads={(sensor_vmid, SENSOR_PATH): {"content": CONN_LOG_FIXTURE}}
    )
    sink = FakeEvidenceSink()

    statements = translate_and_emit(
        source_name="zeek_conn",
        proxmox_client=proxmox,
        sensor_vmid=sensor_vmid,
        node_hostname="pve-test",
        participant_id=uuid4(),
        experience_id=uuid4(),
        session_id=uuid4(),
        sink=sink,
        participant_ip="10.13.13.10",
    )

    assert len(statements) == 2


def test_direct_value_access_method_does_not_touch_proxmox_client():
    sink = FakeEvidenceSink()
    session_id = uuid4()
    response_text = "  Mixed CASE response\twith tab and trailing spaces  "

    statements = translate_and_emit(
        source_name="player_response",
        proxmox_client=None,
        direct_value=response_text,
        participant_id=uuid4(),
        experience_id=uuid4(),
        session_id=session_id,
        sink=sink,
    )

    assert len(statements) == 1
    statement = statements[0]
    assert statement["object"]["id"] == f"forgerange://session/{session_id}/response"
    assert statement["verb"]["id"] == "https://w3id.org/xapi/forgerange/verbs/responded"

    # Captured byte-for-byte: casing and whitespace preserved, never
    # normalized or compared to anything.
    evidence_data = statement["context"]["extensions"][EXT_EVIDENCE_DATA]
    assert evidence_data["response_text"] == response_text

    # The engine never touches proxmox_client for direct_value sources —
    # passing None and still succeeding proves it.
