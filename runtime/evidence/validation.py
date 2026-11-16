from __future__ import annotations

import ipaddress
from datetime import datetime


class EvidenceValidationError(Exception):
    pass


def _check_datetime(value) -> None:
    try:
        float(value)
        return
    except (TypeError, ValueError):
        pass

    try:
        datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError as exc:
        raise EvidenceValidationError(
            f"Value {value!r} is not a valid datetime (epoch or ISO8601)"
        ) from exc


def _check_ipv4(value) -> None:
    try:
        ipaddress.IPv4Address(str(value))
    except ValueError as exc:
        raise EvidenceValidationError(f"Value {value!r} is not a valid IPv4 address") from exc


def _check_integer(value) -> None:
    try:
        int(value)
    except (TypeError, ValueError) as exc:
        raise EvidenceValidationError(f"Value {value!r} is not a valid integer") from exc


def _check_string(value) -> None:
    if value is None:
        raise EvidenceValidationError("Value is None, expected a string")


TYPE_CHECKS = {
    "datetime": _check_datetime,
    "ipv4": _check_ipv4,
    "integer": _check_integer,
    "string": _check_string,
}


def validate_record(record: dict, schema_fields: dict) -> None:
    """
    Validate that `record` satisfies an evidence schema's declared `fields`
    (name -> type-name). Raises EvidenceValidationError on the first missing
    field or type mismatch. `record` may carry extra keys beyond the schema's
    declared fields (e.g. descriptor-only context data) — those are ignored.
    """
    for field_name, type_name in schema_fields.items():
        if field_name not in record:
            raise EvidenceValidationError(
                f"Record missing required schema field '{field_name}'"
            )

        checker = TYPE_CHECKS.get(type_name)
        if checker is None:
            raise EvidenceValidationError(
                f"Schema declares unknown type '{type_name}' for field "
                f"'{field_name}'"
            )

        checker(record[field_name])


def _coerce_datetime(value) -> float:
    """Normalize an epoch-float-ish or ISO8601 value to a comparable epoch float."""
    try:
        return float(value)
    except (TypeError, ValueError):
        pass

    return datetime.fromisoformat(str(value).replace("Z", "+00:00")).timestamp()


def coerce_record(record: dict, schema_fields: dict) -> dict:
    """
    Return a copy of `record` with schema-declared integer fields cast to
    int, and datetime fields normalized to a comparable epoch float (values
    arrive as strings from text-based formats). Call after validate_record.
    """
    coerced = dict(record)
    for field_name, type_name in schema_fields.items():
        if field_name not in coerced:
            continue
        if type_name == "integer":
            coerced[field_name] = int(coerced[field_name])
        elif type_name == "datetime":
            coerced[field_name] = _coerce_datetime(coerced[field_name])
    return coerced
