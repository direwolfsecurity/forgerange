"""Your own frameworks: a state task list, a course outline, a certification
objective list. The admin makes one on the Frameworks page (a short key and a
name), then uploads a CSV of its items. Learning packs map to them the same
way as to MITRE: "<key>:<id>", like cte:502.

CSV columns (first row = headers, any order):
    id           required. Letters, digits, dots, dashes, underscores.
    name         required. What the item says.
    kind         optional. Like "task" or "section". Default "item".
    parent       optional. The id of the item this one sits under.
    description  optional.
    url          optional. http(s) only.
"""

from __future__ import annotations

import csv
import hashlib
import io
import re

from .catalog import Catalog, CatalogError, Item, clean_text

# The MITRE keys are taken: their IDs have fixed shapes the checkers know.
RESERVED_KEYS = {"attack", "d3fend", "car", "engage", "atlas", "capec", "cwe"}
KEY = re.compile(r"^[a-z][a-z0-9]{1,15}$")
ITEM_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
KIND = re.compile(r"^[a-z][a-z0-9_-]{0,31}$")
MAX_ROWS = 20000
UPLOAD_HINT = "a .csv file with the columns id and name (and, if you like, kind, parent, description, url)"


def key_problem(key: str) -> str | None:
    """Why this key can't be used, or None."""
    if not KEY.match(key or ""):
        return "The key must be 2 to 16 lowercase letters or digits, starting with a letter (like cte)."
    if key in RESERVED_KEYS:
        return f"{key} is a MITRE catalog. Pick another key."
    return None


def _decode(data: bytes) -> str:
    """Excel saves CSV as UTF-8 with a BOM, or as Windows-1252. Take either."""
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1252", errors="replace")


def _pick_file(files: dict[str, bytes]) -> tuple[str, bytes]:
    csvs = [(name, data) for name, data in files.items() if name.lower().endswith(".csv")]
    if len(csvs) != 1:
        raise CatalogError("Upload one .csv file.")
    return csvs[0]


def parse(key: str, files: dict[str, bytes]) -> Catalog:
    name, data = _pick_file(files)
    text = _decode(data)
    reader = csv.DictReader(io.StringIO(text))
    headers = [h.strip().lower() for h in (reader.fieldnames or [])]
    if "id" not in headers or "name" not in headers:
        raise CatalogError(f"{name}: the first row must name the columns, with at least id and name.")
    reader.fieldnames = headers

    version = "csv " + hashlib.sha256(data).hexdigest()[:8]
    catalog = Catalog(key=key, version=version)
    problems: list[str] = []
    for line, row in enumerate(reader, start=2):
        if line > MAX_ROWS + 1:
            raise CatalogError(f"{name}: more than {MAX_ROWS} rows.")
        cells = {k: (v or "").strip() for k, v in row.items() if k}
        if not any(cells.values()):
            continue
        item_id, item_name = cells.get("id", ""), cells.get("name", "")
        kind = (cells.get("kind") or "item").lower()
        parent = cells.get("parent") or None
        url = cells.get("url") or None
        if not ITEM_ID.match(item_id):
            problems.append(f"line {line}: id {item_id!r} must be letters, digits, dots, dashes or underscores")
        elif item_id in catalog.items:
            problems.append(f"line {line}: id {item_id} is used twice")
        if not item_name:
            problems.append(f"line {line}: no name")
        if not KIND.match(kind):
            problems.append(f"line {line}: kind {kind!r} must be one lowercase word")
        if parent and not ITEM_ID.match(parent):
            problems.append(f"line {line}: parent {parent!r} is not a valid id")
        if url and not url.lower().startswith(("http://", "https://")):
            problems.append(f"line {line}: url must start with http:// or https://")
        if len(problems) >= 20:
            break
        if problems:
            continue
        catalog.items[item_id] = Item(
            external_id=item_id, kind=kind, name=clean_text(item_name, 500),
            description=clean_text(cells.get("description"), 5000), url=url, parent=parent,
        )

    missing = sorted({i.parent for i in catalog.items.values() if i.parent and i.parent not in catalog.items})
    if missing and not problems:
        problems.append("parent ids not found in the file: " + ", ".join(missing[:10]))
    if problems:
        raise CatalogError(f"{name}: " + "; ".join(problems[:20]))
    return catalog
