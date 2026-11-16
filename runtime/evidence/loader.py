from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

EVIDENCE_CONFIG_PATH = Path("config/evidence")


class EvidenceConfigError(Exception):
    pass


@dataclass(frozen=True)
class EvidenceSource:
    source_id: str
    emits: str
    access: dict
    field_map: dict
    descriptor_map: dict
    verb_iri: str
    object_iri_template: str


@dataclass(frozen=True)
class EvidenceSchema:
    evidence_type: str
    fields: dict


def load_source(source_name: str) -> EvidenceSource:
    path = EVIDENCE_CONFIG_PATH / "source" / f"{source_name}.json"
    if not path.exists():
        raise EvidenceConfigError(f"Evidence source not found: {path}")

    with open(path) as f:
        raw = json.load(f)

    return EvidenceSource(
        source_id=raw["source_id"],
        emits=raw["emits"],
        access=raw["access"],
        field_map=raw["field_map"],
        descriptor_map=raw.get("descriptor_map", {}),
        verb_iri=raw["verb_iri"],
        object_iri_template=raw["object_iri_template"],
    )


def load_schema(schema_name: str) -> EvidenceSchema:
    path = EVIDENCE_CONFIG_PATH / "schema" / f"{schema_name}.json"
    if not path.exists():
        raise EvidenceConfigError(f"Evidence schema not found: {path}")

    with open(path) as f:
        raw = json.load(f)

    return EvidenceSchema(
        evidence_type=raw["evidence_type"],
        fields=raw["fields"],
    )


def load_source_and_schema(source_name: str) -> tuple[EvidenceSource, EvidenceSchema]:
    source = load_source(source_name)

    schema_path = EVIDENCE_CONFIG_PATH / "schema" / f"{source.emits}.json"
    if not schema_path.exists():
        raise EvidenceConfigError(
            f"Evidence source '{source_name}' emits '{source.emits}', but no "
            f"matching schema file exists at {schema_path}"
        )

    return source, load_schema(source.emits)
