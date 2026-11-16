from __future__ import annotations

from typing import Callable


class UnknownEvidenceFormatError(Exception):
    pass


def parse_zeek_tsv(raw_text: str) -> list[dict]:
    """
    Parse a Zeek TSV log (e.g. conn.log): finds the `#fields` header line for
    column names, then reads subsequent tab-separated data rows into dicts
    keyed by raw Zeek field name. Other `#`-prefixed lines (#separator, #path,
    #types, #close, ...) are metadata and skipped.
    """
    columns: list[str] | None = None
    records: list[dict] = []

    for line in raw_text.splitlines():
        if not line:
            continue

        if line.startswith("#fields"):
            columns = line.split("\t")[1:]
            continue

        if line.startswith("#"):
            continue

        if columns is None:
            raise UnknownEvidenceFormatError(
                "zeek_tsv: encountered a data line before a #fields header"
            )

        values = line.split("\t")
        records.append(dict(zip(columns, values)))

    return records


def parse_single_value(raw_text: str) -> list[dict]:
    """
    Wrap a single already-in-hand string (e.g. a player's response text) into
    exactly one record — no artifact to split into rows, unlike log formats.
    """
    return [{"value": raw_text}]


FORMAT_PARSERS: dict[str, Callable[[str], list[dict]]] = {
    "zeek_tsv": parse_zeek_tsv,
    "single_value": parse_single_value,
}


def parse(format_name: str, raw_text: str) -> list[dict]:
    parser = FORMAT_PARSERS.get(format_name)
    if parser is None:
        raise UnknownEvidenceFormatError(
            f"Unknown evidence format '{format_name}'. Known formats: "
            f"{sorted(FORMAT_PARSERS)}"
        )
    return parser(raw_text)
