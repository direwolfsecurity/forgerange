from __future__ import annotations

from uuid import uuid4

import pytest

from runtime.evidence.engine import (
    EXT_EXPERIENCE,
    EXT_SESSION,
    EXT_SOLVE_DESCRIPTOR,
    EXT_SOURCE,
    translate_and_emit,
)
from runtime.evidence.loader import EvidenceConfigError, load_source_and_schema
from runtime.evidence.parsers import UnknownEvidenceFormatError, parse
from runtime.evidence.validation import EvidenceValidationError, coerce_record
from runtime.tests.fakes import FakeEvidenceSink, FakeProxmoxClient

CONN_LOG_FIXTURE = (
    "#separator \\x09\n"
    "#set_separator\t,\n"
    "#empty_field\t(empty)\n"
    "#unset_field\t-\n"
    "#path\tconn\n"
    "#open\t2026-07-08-12-00-00\n"
    "#fields\tts\tuid\tid.orig_h\tid.orig_p\tid.resp_h\tid.resp_p\tproto\tservice\t"
    "duration\torig_bytes\tresp_bytes\tconn_state\n"
    "#types\ttime\tstring\taddr\tport\taddr\tport\tenum\tstring\tinterval\tcount\t"
    "count\tstring\n"
    "1751980800.123456\tCHhAvVGS1DHFjwGM9\t10.13.13.10\t53214\t10.13.13.50\t2222\t"
    "tcp\tssh\t0.523\t120\t340\tSF\n"
    "1751980805.654321\tCXWv9L2CYZgFqRzYSg\t10.13.13.10\t53215\t10.13.13.50\t80\t"
    "tcp\thttp\t0.045\t80\t512\tSF\n"
    "#close\t2026-07-08-12-05-00\n"
)

SENSOR_PATH = "/opt/zeek/logs/current/conn.log"


def test_load_source_and_schema_resolves_zeek_conn():
    source, schema = load_source_and_schema("zeek_conn")

    assert source.emits == "network_connection"
    assert source.access["method"] == "guest_agent_file_read"
    assert source.access["format"] == "zeek_tsv"
    assert schema.evidence_type == "network_connection"
    assert set(schema.fields) == {
        "timestamp",
        "sensor_id",
        "source_ip",
        "destination_ip",
        "destination_port",
        "protocol",
    }


def test_load_source_nonexistent_raises():
    with pytest.raises(EvidenceConfigError):
        load_source_and_schema("does_not_exist")


def test_zeek_tsv_parser_reads_fields_header_and_data_rows():
    records = parse("zeek_tsv", CONN_LOG_FIXTURE)

    assert len(records) == 2
    assert records[0]["id.resp_h"] == "10.13.13.50"
    assert records[0]["id.resp_p"] == "2222"
    assert records[0]["proto"] == "tcp"
    assert records[1]["id.resp_p"] == "80"


def test_unknown_format_raises_clearly():
    with pytest.raises(UnknownEvidenceFormatError, match="bogus_format"):
        parse("bogus_format", CONN_LOG_FIXTURE)


def test_coerce_record_casts_declared_integer_fields():
    record = {"destination_port": "2222", "protocol": "tcp"}
    schema_fields = {"destination_port": "integer", "protocol": "string"}

    coerced = coerce_record(record, schema_fields)

    assert coerced["destination_port"] == 2222
    assert isinstance(coerced["destination_port"], int)
    assert coerced["protocol"] == "tcp"


def test_translate_and_emit_end_to_end():
    sensor_vmid = 108
    proxmox = FakeProxmoxClient(
        file_reads={(sensor_vmid, SENSOR_PATH): {"content": CONN_LOG_FIXTURE}}
    )
    sink = FakeEvidenceSink()
    participant_id = uuid4()
    experience_id = uuid4()
    session_id = uuid4()

    statements = translate_and_emit(
        source_name="zeek_conn",
        proxmox_client=proxmox,
        sensor_vmid=sensor_vmid,
        node_hostname="pve-test",
        participant_id=participant_id,
        experience_id=experience_id,
        session_id=session_id,
        sink=sink,
    )

    assert len(statements) == 2
    assert sink.emitted == statements

    first = statements[0]
    assert first["actor"]["account"]["name"] == str(participant_id)
    assert first["verb"]["id"] == "https://w3id.org/xapi/forgerange/verbs/connected"
    assert first["object"]["id"] == "forgerange://network/10.13.13.50:2222"

    extensions = first["context"]["extensions"]
    assert extensions[EXT_EXPERIENCE] == str(experience_id)
    assert extensions[EXT_SESSION] == str(session_id)
    assert extensions[EXT_SOURCE] == "zeek_conn"
    assert extensions[EXT_SOLVE_DESCRIPTOR] == {
        "duration_s": "0.523",
        "bytes_orig": "120",
        "bytes_resp": "340",
    }

    second = statements[1]
    assert second["object"]["id"] == "forgerange://network/10.13.13.50:80"


def test_missing_field_map_raw_key_raises_validation_error():
    # A truncated data row (fewer tab-fields than the #fields header) —
    # dict(zip(...)) silently drops the trailing columns, so id.resp_p (which
    # field_map needs for destination_port) ends up missing from this record.
    short_row_fixture = (
        "#fields\tts\tuid\tid.orig_h\tid.orig_p\tid.resp_h\n"
        "1751980800.123456\tCHhAvVGS1DHFjwGM9\t10.13.13.10\t53214\t10.13.13.50\n"
    )
    sensor_vmid = 108
    proxmox = FakeProxmoxClient(
        file_reads={(sensor_vmid, SENSOR_PATH): {"content": short_row_fixture}}
    )
    sink = FakeEvidenceSink()

    with pytest.raises(EvidenceValidationError):
        translate_and_emit(
            source_name="zeek_conn",
            proxmox_client=proxmox,
            sensor_vmid=sensor_vmid,
            node_hostname="pve-test",
            participant_id=uuid4(),
            experience_id=uuid4(),
            session_id=uuid4(),
            sink=sink,
        )

    assert sink.emitted == []


def test_guest_file_read_truncation_propagates_as_error():
    sensor_vmid = 108
    proxmox = FakeProxmoxClient(
        file_reads={
            (sensor_vmid, SENSOR_PATH): {"content": "", "truncated": True}
        }
    )
    sink = FakeEvidenceSink()

    with pytest.raises(RuntimeError, match="truncated"):
        translate_and_emit(
            source_name="zeek_conn",
            proxmox_client=proxmox,
            sensor_vmid=sensor_vmid,
            node_hostname="pve-test",
            participant_id=uuid4(),
            experience_id=uuid4(),
            session_id=uuid4(),
            sink=sink,
        )

    assert sink.emitted == []
