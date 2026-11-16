from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Protocol
from uuid import UUID

from runtime.evidence.loader import load_source_and_schema
from runtime.evidence.parsers import parse
from runtime.evidence.sink import EvidenceSink
from runtime.evidence.validation import (
    EvidenceValidationError,
    coerce_record,
    validate_record,
)

EXT_EXPERIENCE = "https://forgerange.local/extensions/experience_id"
EXT_SESSION = "https://forgerange.local/extensions/session_id"
EXT_SOURCE = "https://forgerange.local/extensions/source"
EXT_SOLVE_DESCRIPTOR = "https://forgerange.local/extensions/solve_descriptor"
EXT_ANCHOR = "https://forgerange.local/extensions/anchor_id"
EXT_EVIDENCE_DATA = "https://forgerange.local/extensions/evidence_data"


class EvidenceConfigError(Exception):
    pass


class GuestFileReader(Protocol):
    def guest_file_read(
        self, vmid: int, path: str, *, node_hostname: str | None = None
    ) -> str:
        ...


ACCESS_METHODS = {"guest_agent_file_read", "direct_value"}


def _pull_raw_text(
    *,
    proxmox_client: GuestFileReader | None,
    access: dict,
    sensor_vmid: int | None,
    node_hostname: str | None,
    direct_value: str | None,
) -> str:
    method = access.get("method")

    if method == "guest_agent_file_read":
        if proxmox_client is None or sensor_vmid is None:
            raise EvidenceConfigError(
                "access method 'guest_agent_file_read' requires proxmox_client "
                "and sensor_vmid"
            )
        return proxmox_client.guest_file_read(
            sensor_vmid, access["path"], node_hostname=node_hostname
        )

    if method == "direct_value":
        if direct_value is None:
            raise EvidenceConfigError(
                "access method 'direct_value' requires a direct_value argument"
            )
        return direct_value

    raise EvidenceConfigError(
        f"Unknown evidence access method '{method}'. Known methods: "
        f"{sorted(ACCESS_METHODS)}"
    )


def _build_statement(
    *,
    canonical_record: dict,
    descriptor: dict,
    source_id: str,
    verb_iri: str,
    object_iri_template: str,
    participant_id: UUID,
    experience_id: UUID,
    session_id: UUID,
    anchor_id: UUID | None,
) -> dict:
    template_values = {**canonical_record, "session_id": str(session_id)}

    extensions = {
        EXT_EXPERIENCE: str(experience_id),
        EXT_SESSION: str(session_id),
        EXT_SOURCE: source_id,
        # The full canonical (schema-validated) record, not just whatever
        # subset the object-IRI template happens to reference — otherwise a
        # field like player_response's response_text would be validated but
        # never actually land anywhere in the emitted statement.
        EXT_EVIDENCE_DATA: canonical_record,
        EXT_SOLVE_DESCRIPTOR: descriptor,
    }
    if anchor_id is not None:
        extensions[EXT_ANCHOR] = str(anchor_id)

    return {
        "actor": {
            "objectType": "Agent",
            "account": {
                "homePage": "https://forgerange.local",
                "name": str(participant_id),
            },
        },
        "verb": {"id": verb_iri},
        "object": {
            "id": object_iri_template.format(**template_values),
            "objectType": "Activity",
        },
        "context": {"extensions": extensions},
    }


def _in_scope(
    canonical_record: dict,
    *,
    time_window: tuple[datetime, datetime] | None,
    participant_ip: str | None,
) -> bool:
    if time_window is not None:
        start, end = time_window
        ts = canonical_record.get("timestamp")
        if ts is None:
            return False
        ts_dt = datetime.fromtimestamp(float(ts), tz=timezone.utc)
        if not (start <= ts_dt <= end):
            return False

    if participant_ip is not None:
        if canonical_record.get("source_ip") != participant_ip:
            return False

    return True


def translate_and_emit(
    *,
    source_name: str,
    session_id: UUID,
    participant_id: UUID,
    experience_id: UUID,
    sink: EvidenceSink,
    proxmox_client: GuestFileReader | None = None,
    sensor_vmid: int | None = None,
    node_hostname: str | None = None,
    direct_value: str | None = None,
    anchor_id: UUID | None = None,
    time_window: tuple[datetime, datetime] | None = None,
    participant_ip: str | None = None,
) -> list[dict]:
    """
    Load an evidence source + its schema, pull the raw artifact (via Proxmox
    guest-agent file-read, or directly from `direct_value` for sources with
    no artifact to fetch), parse it, map + validate each record against the
    schema, optionally scope by time window / participant IP, and emit one
    xAPI statement per in-scope record to `sink`. Returns the emitted
    statements.
    """
    source, schema = load_source_and_schema(source_name)

    raw_text = _pull_raw_text(
        proxmox_client=proxmox_client,
        access=source.access,
        sensor_vmid=sensor_vmid,
        node_hostname=node_hostname,
        direct_value=direct_value,
    )

    raw_records = parse(source.access["format"], raw_text)

    emitted: list[dict] = []

    for raw_record in raw_records:
        canonical_record = _apply_field_map(raw_record, source.field_map, strict=True)

        # Context the engine supplies from the pull, not the source's
        # field_map — sensor_id is which sensor pulled this record;
        # timestamp is a fallback for sources with no per-record raw
        # timestamp (network_connection already has one via field_map, so
        # this only ever fires for sources like player_response).
        canonical_record.setdefault(
            "timestamp", datetime.now(timezone.utc).timestamp()
        )
        if sensor_vmid is not None:
            canonical_record.setdefault("sensor_id", str(sensor_vmid))

        validate_record(canonical_record, schema.fields)
        canonical_record = coerce_record(canonical_record, schema.fields)

        if not _in_scope(
            canonical_record,
            time_window=time_window,
            participant_ip=participant_ip,
        ):
            continue

        descriptor = _apply_field_map(raw_record, source.descriptor_map, strict=False)

        statement = _build_statement(
            canonical_record=canonical_record,
            descriptor=descriptor,
            source_id=source.source_id,
            verb_iri=source.verb_iri,
            object_iri_template=source.object_iri_template,
            participant_id=participant_id,
            experience_id=experience_id,
            session_id=session_id,
            anchor_id=anchor_id,
        )

        sink.emit(statement)
        emitted.append(statement)

    return emitted


def _apply_field_map(raw_record: dict, field_map: dict, *, strict: bool) -> dict:
    """
    strict=True (field_map, schema-required): a raw key the record doesn't
    have is a validation failure — the record can't produce valid canonical
    data.
    strict=False (descriptor_map, context-only): descriptor fields are best-
    effort ("as available from conn.log") — a missing raw key is silently
    skipped rather than failing the whole record.
    """
    mapped: dict[str, Any] = {}
    for canonical_key, raw_key in field_map.items():
        if raw_key not in raw_record:
            if strict:
                raise EvidenceValidationError(
                    f"field_map references raw key '{raw_key}' (for "
                    f"'{canonical_key}') not present in the parsed record"
                )
            continue
        mapped[canonical_key] = raw_record[raw_key]
    return mapped
