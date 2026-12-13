# app/services/range_assets_csv.py
#
# The range inventory as a CSV file, both ways. Pure functions, no database.
#
# The addresses column holds every address of a device, separated by ";":
#     172.16.11.254 vlan 110 GREY; 172.16.12.254 vlan 120 WHITECELL
# Each part is: address (optionally with /size, like 172.31.101.2/30),
# then optional "vlan N", then an optional label.
# Lines that start with "#" are comments.

from __future__ import annotations

import csv
import io
from dataclasses import dataclass
from typing import Optional

from pydantic import ValidationError

from app.schemas.range_asset import RangeAssetCreate

COLUMNS: list[str] = [
    "name", "kind", "zone", "role", "platform", "mgmt_address", "addresses",
    "seat_network", "host", "login_user", "ssh_alias", "build_guide",
    "status", "oxidized_name", "oxidized_model", "oxidized_group", "ssh_port",
    "check_name", "greyctl_name", "notes",
]
REQUIRED: set[str] = {"name", "kind", "zone"}


@dataclass
class ParsedRow:
    line: int
    name: Optional[str]
    asset: Optional[RangeAssetCreate]
    error: Optional[str]


def parse_addresses(cell: str) -> list[dict]:
    """Turn '1.2.3.4 vlan 10 LABEL; 5.6.7.8' into a list of dicts."""
    out: list[dict] = []
    for part in cell.split(";"):
        words = part.split()
        if not words:
            continue
        entry: dict = {"address": words[0]}
        rest = words[1:]
        if len(rest) >= 2 and rest[0].lower() == "vlan":
            if not rest[1].isdigit():
                raise ValueError(f"vlan must be a number in {part.strip()!r}")
            entry["vlan"] = int(rest[1])
            rest = rest[2:]
        if rest:
            entry["label"] = " ".join(rest)
        out.append(entry)
    return out


def format_addresses(addresses: list[dict]) -> str:
    parts: list[str] = []
    for a in addresses:
        words = [a["address"] + (f"/{a['prefix']}" if a.get("prefix") is not None else "")]
        if a.get("vlan") is not None:
            words += ["vlan", str(a["vlan"])]
        if a.get("label"):
            words.append(a["label"])
        parts.append(" ".join(words))
    return "; ".join(parts)


def _error_text(err: ValidationError) -> str:
    msgs = []
    for e in err.errors():
        where = ".".join(str(p) for p in e["loc"]) or "row"
        msg = e["msg"].removeprefix("Value error, ")
        msgs.append(f"{where}: {msg}")
    return "; ".join(msgs)


def parse_csv(text: str) -> tuple[list[ParsedRow], Optional[str]]:
    """Parse the whole file. Returns (rows, file_error)."""
    # Drop comment and blank lines, but remember each kept line's real
    # number so errors point at the right line in the file.
    lines = text.lstrip("﻿").splitlines()
    kept = [
        (number, ln)
        for number, ln in enumerate(lines, start=1)
        if ln.strip() and not ln.lstrip().startswith("#")
    ]
    reader = csv.DictReader(io.StringIO("\n".join(ln for _, ln in kept)))

    header = [h.strip() for h in (reader.fieldnames or [])]
    missing = REQUIRED - set(header)
    if missing:
        return [], "the header row needs these columns: " + ", ".join(sorted(missing))
    unknown = [h for h in header if h and h not in COLUMNS]
    if unknown:
        return [], "unknown columns: " + ", ".join(unknown)
    reader.fieldnames = header

    rows: list[ParsedRow] = []
    seen: set[str] = set()
    for raw in reader:
        line = kept[reader.line_num - 1][0]
        values = {k: (v or "").strip() for k, v in raw.items() if k}
        if not any(values.values()):
            continue
        name = values.get("name") or None
        data: dict = {k: v for k, v in values.items() if v != ""}
        try:
            if "addresses" in data:
                data["addresses"] = parse_addresses(data["addresses"])
            asset = RangeAssetCreate(**data)
        except ValidationError as e:
            rows.append(ParsedRow(line, name, None, _error_text(e)))
            continue
        except ValueError as e:
            rows.append(ParsedRow(line, name, None, f"addresses: {e}"))
            continue
        if asset.name in seen:
            rows.append(ParsedRow(line, name, None, "this name is used twice in the file"))
            continue
        seen.add(asset.name)
        rows.append(ParsedRow(line, asset.name, asset, None))
    return rows, None


def to_csv(assets: list[dict]) -> str:
    """Write assets (dicts with the COLUMNS keys) as CSV text."""
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=COLUMNS, lineterminator="\n")
    writer.writeheader()
    for a in assets:
        row = {k: a.get(k) for k in COLUMNS}
        row["addresses"] = format_addresses(a.get("addresses") or [])
        writer.writerow({k: ("" if v is None else v) for k, v in row.items()})
    return buf.getvalue()
