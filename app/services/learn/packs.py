"""Read packs out of a learn repo archive (a GitHub zip or an uploaded zip)
and check them. The rules match the learn repo's schema/ folder; the repo's
own CI checks them too, but a hand-made zip might not have been through it.
"""

from __future__ import annotations

import io
import json
import re
import zipfile
from dataclasses import dataclass, field

from .netmap.check import check_map
from .packets.builder import check_builder
from .pcap.exercise import check_exercise
from ..practice.lab import check_lab

FRAMEWORK_REF = re.compile(
    r"^(attack:(T[0-9]{4}(\.[0-9]{3})?|TA[0-9]{4}|M[0-9]{4}|DS[0-9]{4}|DC[0-9]{4}|DET[0-9]{4}|AN[0-9]{4})"
    r"|d3fend:D3-[A-Z0-9]+|car:CAR-[0-9]{4}-[0-9]{2}-[0-9]{3}|engage:(EAC|EAP|SAC|SAP|EGO|EST|ENG)[0-9]{4}"
    r"|atlas:AML\.(T[0-9]{4}(\.[0-9]{3})?|TA[0-9]{4}|M[0-9]{4}|CS[0-9]{4})|capec:CAPEC-[0-9]+|cwe:CWE-[0-9]+"
    # Your own frameworks (a task list loaded from CSV): any other key.
    r"|(?!(attack|d3fend|car|engage|atlas|capec|cwe):)[a-z][a-z0-9]{1,15}:[A-Za-z0-9][A-Za-z0-9._-]{0,63})$"
)
SLUG = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
VERSION = re.compile(r"^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$")
IMAGE = re.compile(r"^images/[a-z0-9]+([-_][a-z0-9]+)*\.(png|jpg|jpeg|webp)$")
HTML_TAG = re.compile(r"<\s*[A-Za-z!/]")

# Pack type -> the file its items are in.
TYPES = {"flashcards": ("cards.json", "cards"), "pcap": ("exercise.json", "questions"),
         "netmap": ("map.json", "questions"), "packets": ("builder.json", "puzzles"),
         # Practice labs (VMs on Proxmox) come from the labs repo, through the same Content library.
         "lab": ("lab.json", "tasks")}
LEVELS = {"intro", "core", "advanced"}
PACK_KEYS = {"schema", "id", "type", "title", "summary", "version", "level", "minutes", "language",
             "frameworks", "tags", "authors", "license",
             # Who puts it out and when (learn repo, 2026-12-04). Optional here, so older releases still load.
             "publisher", "released", "changes"}
LICENSES = {"CC-BY-SA-4.0", "CC-BY-4.0", "CC-BY-NC-SA-4.0", "CC0-1.0"}
DATE = re.compile(r"^20[0-9]{2}-(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01])$")
CARD_KEYS = {"id", "front", "back", "hint", "image", "image_alt", "frameworks"}

MAX_ARCHIVE_BYTES = 200 * 1024 * 1024
MAX_JSON_BYTES = 5 * 1024 * 1024
MAX_IMAGE_BYTES = 1_000_000
MAX_CARDS = 500

# Only real pictures: the first bytes must match the file type.
MAGIC = {
    "png": (b"\x89PNG\r\n\x1a\n",),
    "jpg": (b"\xff\xd8\xff",),
    "jpeg": (b"\xff\xd8\xff",),
    "webp": (b"RIFF",),
}


class ArchiveError(ValueError):
    """The archive can't be read at all. Message is for people."""


@dataclass
class ParsedPack:
    key: str
    meta: dict
    items: list[dict]
    images: dict[str, bytes] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)
    settings: dict = field(default_factory=dict)  # pcap: scenario, options, intro; netmap: the map; packets: hosts, values, intro; lab: machines, setup, objective

    @property
    def frameworks(self) -> list[str]:
        return list(self.meta.get("frameworks") or [])


def version_tuple(version: str) -> tuple[int, int, int]:
    match = VERSION.match(version or "")
    if not match:
        return (0, 0, 0)
    return (int(match.group(1)), int(match.group(2)), int(match.group(3)))


def _text(value, name: str, low: int, high: int, errors: list[str], where: str, required: bool = True) -> None:
    if value is None:
        if required:
            errors.append(f"{where}: {name} is missing")
        return
    if not isinstance(value, str) or not (low <= len(value) <= high):
        errors.append(f"{where}: {name} must be text, {low} to {high} characters")
    elif HTML_TAG.search(value):
        errors.append(f"{where}: {name} has an HTML tag; use plain text")


def _refs(value, errors: list[str], where: str) -> None:
    if value is None:
        return
    if not isinstance(value, list) or len(value) > 50:
        errors.append(f"{where}: frameworks must be a list (at most 50)")
        return
    for ref in value:
        if not isinstance(ref, str) or not FRAMEWORK_REF.match(ref):
            errors.append(f"{where}: {ref!r} is not a framework ID like attack:T1046 or cte:502")


def check_meta(meta: dict, folder: str) -> list[str]:
    where = f"{folder}/pack.json"
    errors: list[str] = []
    if not isinstance(meta, dict):
        return [f"{where}: not a JSON object"]
    extra = set(meta) - PACK_KEYS
    if extra:
        errors.append(f"{where}: unknown fields {sorted(extra)}")
    if meta.get("schema") != 1:
        errors.append(f"{where}: schema must be 1 (this ForgeRange reads pack format 1)")
    key = meta.get("id")
    if not isinstance(key, str) or not SLUG.match(key) or len(key) > 64:
        errors.append(f"{where}: id must be lowercase words joined by dashes")
    elif key != folder:
        errors.append(f"{where}: id {key!r} does not match the folder {folder!r}")
    if meta.get("type") not in TYPES:
        errors.append(f"{where}: type must be one of {sorted(TYPES)}")
    _text(meta.get("title"), "title", 1, 80, errors, where)
    _text(meta.get("summary"), "summary", 1, 300, errors, where)
    if not isinstance(meta.get("version"), str) or not VERSION.match(meta["version"]):
        errors.append(f"{where}: version must look like 1.0.0")
    if meta.get("level") not in LEVELS:
        errors.append(f"{where}: level must be intro, core or advanced")
    minutes = meta.get("minutes")
    if not isinstance(minutes, int) or isinstance(minutes, bool) or not 1 <= minutes <= 240:
        errors.append(f"{where}: minutes must be a whole number from 1 to 240")
    _refs(meta.get("frameworks"), errors, where)
    for name in ("tags", "authors"):
        value = meta.get(name)
        if value is not None and (not isinstance(value, list) or not all(isinstance(v, str) for v in value)):
            errors.append(f"{where}: {name} must be a list of text")
    errors += _release_errors(meta, where)
    return errors


def _release_errors(meta: dict, where: str) -> list[str]:
    """publisher, license, released, changes: optional, but right when given."""
    errors: list[str] = []
    _text(meta.get("publisher"), "publisher", 1, 80, errors, where, required=False)
    if meta.get("license") is not None and meta["license"] not in LICENSES:
        errors.append(f"{where}: license must be one of {sorted(LICENSES)}")
    released = meta.get("released")
    if released is not None and not (isinstance(released, str) and DATE.match(released)):
        errors.append(f"{where}: released must be a date like 2026-12-04")
    changes = meta.get("changes")
    if changes is None:
        return errors
    if not isinstance(changes, list) or not 1 <= len(changes) <= 100:
        return errors + [f"{where}: changes must be a list of 1 to 100 entries"]
    for change in changes:
        if (not isinstance(change, dict) or set(change) != {"version", "date", "notes"}
                or not isinstance(change["version"], str) or not VERSION.match(change["version"])
                or not isinstance(change["date"], str) or not DATE.match(change["date"])):
            return errors + [f"{where}: each entry in changes needs version (1.0.0), date (2026-12-04) and notes"]
        _text(change["notes"], f"changes {change['version']} notes", 1, 300, errors, where)
    if isinstance(meta.get("version"), str) and changes[0]["version"] != meta["version"]:
        errors.append(f"{where}: changes must start with this version ({meta['version']})")
    return errors


def check_cards(doc, folder: str, files: dict[str, bytes]) -> tuple[list[dict], dict[str, bytes], list[str]]:
    where = f"{folder}/cards.json"
    errors: list[str] = []
    if not isinstance(doc, dict) or not isinstance(doc.get("cards"), list):
        return [], {}, [f"{where}: must be {{\"cards\": [...]}}"]
    cards = doc["cards"]
    if not 1 <= len(cards) <= MAX_CARDS:
        errors.append(f"{where}: needs 1 to {MAX_CARDS} cards")
    seen: set[str] = set()
    images: dict[str, bytes] = {}
    clean: list[dict] = []
    for index, card in enumerate(cards):
        spot = f"{where} card {index + 1}"
        if not isinstance(card, dict):
            errors.append(f"{spot}: not an object")
            continue
        extra = set(card) - CARD_KEYS
        if extra:
            errors.append(f"{spot}: unknown fields {sorted(extra)}")
        card_id = card.get("id")
        if not isinstance(card_id, str) or not SLUG.match(card_id) or len(card_id) > 64:
            errors.append(f"{spot}: id must be lowercase words joined by dashes")
        elif card_id in seen:
            errors.append(f"{spot}: id {card_id!r} is used twice")
        else:
            seen.add(card_id)
            spot = f"{where} card {card_id}"
        _text(card.get("front"), "front", 1, 500, errors, spot)
        _text(card.get("back"), "back", 1, 1500, errors, spot)
        _text(card.get("hint"), "hint", 1, 300, errors, spot, required=False)
        _text(card.get("image_alt"), "image_alt", 1, 200, errors, spot, required=False)
        _refs(card.get("frameworks"), errors, spot)
        image = card.get("image")
        if image is not None:
            if not isinstance(image, str) or not IMAGE.match(image):
                errors.append(f"{spot}: image must be images/<name>.png, .jpg or .webp")
            elif not card.get("image_alt"):
                errors.append(f"{spot}: a picture needs image_alt")
            else:
                data = files.get(f"{folder}/{image}")
                ext = image.rsplit(".", 1)[-1]
                if data is None:
                    errors.append(f"{spot}: missing picture {image}")
                elif len(data) > MAX_IMAGE_BYTES:
                    errors.append(f"{spot}: {image} is over 1 MB")
                elif not data.startswith(MAGIC[ext]) or (ext == "webp" and data[8:12] != b"WEBP"):
                    errors.append(f"{spot}: {image} is not a real {ext} picture")
                else:
                    images[image] = data
        clean.append({k: card[k] for k in ("id", "front", "back", "hint", "image", "image_alt", "frameworks")
                      if k in card})
    return clean, images, errors


def _archive_files(data: bytes) -> dict[str, bytes]:
    """Every file under packs/ (plus catalog.json), paths from the repo root.
    GitHub zips wrap the repo in one folder (learn-v0.1.0/); that is dropped."""
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as error:
        raise ArchiveError("That is not a zip file.") from error
    infos = [i for i in archive.infolist() if not i.is_dir()]
    if sum(i.file_size for i in infos) > MAX_ARCHIVE_BYTES:
        raise ArchiveError("The zip unpacks to more than 200 MB.")
    names = [i.filename for i in infos]
    prefix = ""
    for name in names:
        parts = name.split("/")
        if "packs" in parts[:-1]:
            prefix = "/".join(parts[: parts.index("packs")])
            break
        if parts[-1] == "catalog.json":
            prefix = "/".join(parts[:-1])
            break
    if prefix:
        prefix += "/"
    files: dict[str, bytes] = {}
    for info in infos:
        if not info.filename.startswith(prefix):
            continue
        rel = info.filename[len(prefix):]
        if ".." in rel.split("/") or rel.startswith("/"):
            continue
        if rel == "catalog.json" or rel.startswith("packs/"):
            limit = MAX_IMAGE_BYTES * 2 if "/images/" in rel else MAX_JSON_BYTES
            if info.file_size > limit:
                files[rel] = b""  # too big: reported as a broken file below
                continue
            files[rel] = archive.read(info)
    return files


def _pack_places(files: dict[str, bytes]) -> list[tuple[str, str, str | None]]:
    """Where the packs are: (parent folder, pack folder = id, type folder or None).

    The learn repo keeps packs by kind: packs/<type>/<id>/ (flashcards, pcap, ...).
    Releases before that kept them flat, packs/<id>/; those still load. A folder
    with its own pack.json is a pack; a folder without one holds packs of one type."""
    tops = sorted({rel.split("/")[1] for rel in files if rel.count("/") >= 2 and rel.startswith("packs/")})
    places: list[tuple[str, str, str | None]] = []
    for top in tops:
        inner = sorted({rel.split("/")[2] for rel in files
                        if rel.startswith(f"packs/{top}/") and rel.count("/") >= 3})
        if f"packs/{top}/pack.json" in files or not inner:
            places.append(("packs", top, None))  # the old flat layout (or a broken pack)
        else:
            places += [(f"packs/{top}", folder, top) for folder in inner]
    return places


def read_archive(data: bytes) -> list[ParsedPack]:
    """All packs in a learn repo archive, each with its errors (if any)."""
    files = _archive_files(data)
    places = _pack_places(files)
    if not places and "catalog.json" not in files:
        raise ArchiveError("No packs/ folder or catalog.json found. Is this a learn repo zip?")
    packs: list[ParsedPack] = []
    seen: set[str] = set()
    for parent, folder, kind in places:
        base = f"{parent}/{folder}"
        local = {rel[len(parent) + 1:]: blob for rel, blob in files.items() if rel.startswith(base + "/")}
        if folder in seen:
            packs.append(ParsedPack(key=folder, meta={}, items=[],
                                    errors=[f"{folder}: two packs use this id. Pack ids must be unique."]))
            continue
        seen.add(folder)
        try:
            meta = json.loads(local.get(f"{folder}/pack.json") or b"null")
        except ValueError:
            meta = None
        if meta is None:
            packs.append(ParsedPack(key=folder, meta={}, items=[], errors=[f"{folder}: no readable pack.json"]))
            continue
        errors = check_meta(meta, folder)
        if not errors and kind is not None and meta["type"] != kind:
            errors.append(f"{folder}: its type is {meta['type']} but it is in packs/{kind}/")
        items: list[dict] = []
        images: dict[str, bytes] = {}
        settings: dict = {}
        if not errors:
            item_file, _ = TYPES[meta["type"]]
            try:
                doc = json.loads(local.get(f"{folder}/{item_file}") or b"null")
            except ValueError:
                doc = None
            if doc is None:
                errors.append(f"{folder}: no readable {item_file}")
            elif meta["type"] == "pcap":
                settings, items, item_errors = check_exercise(doc, folder, _refs)
                errors += item_errors
            elif meta["type"] == "netmap":
                settings, items, item_errors = check_map(doc, folder, _refs)
                errors += item_errors
            elif meta["type"] == "packets":
                settings, items, item_errors = check_builder(doc, folder, _refs)
                errors += item_errors
            elif meta["type"] == "lab":
                settings, items, item_errors = check_lab(doc, folder, _refs)
                errors += item_errors
            else:
                items, images, item_errors = check_cards(doc, folder, local)
                errors += item_errors
        packs.append(ParsedPack(key=folder, meta=meta if isinstance(meta, dict) else {}, items=items,
                                images=images, errors=errors, settings=settings if not errors else {}))
    return packs
