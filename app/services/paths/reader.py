"""Read paths out of a learn repo archive and check them.

A path is an ordered set of steps with a story (paths/<id>/path.json plus its
Markdown files). It holds references and words, not activities: each step
points at Learn packs and Practice labs by their ids, and its guide is a
Markdown file. See the learn repo's paths/README.md.

Standard library only: the learn repo's tools/ uses a copy of this file to
check paths before they are released.
"""

from __future__ import annotations

import io
import json
import re
import zipfile
from dataclasses import dataclass, field

SLUG = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
VERSION = re.compile(r"^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$")
DATE = re.compile(r"^20[0-9]{2}-(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01])$")
DOC_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,80}\.md$")
LICENSES = {"CC-BY-SA-4.0", "CC-BY-4.0", "CC-BY-NC-SA-4.0", "CC0-1.0"}
UNITS = {"team", "student"}
AUDIENCES = {"everyone", "teachers"}

PATH_KEYS = {"schema", "id", "title", "summary", "version", "released", "unit", "intro", "authors",
             "publisher", "license", "changes", "steps", "guides"}
STEP_KEYS = {"id", "title", "phase", "doc", "learn", "labs", "services"}
SERVICE_KEYS = {"id", "title", "address", "ports", "from", "ping"}
SERVICE_FROM = {"grey", "inside"}
PORT = re.compile(r"^(tcp|udp)/([0-9]{1,5})$")
# An address: an IPv4 address where {seat} may stand for one number.
ADDRESS = re.compile(r"^([0-9]{1,3}|\{seat\})(\.([0-9]{1,3}|\{seat\})){3}$")
MAX_SERVICES = 10
GUIDE_KEYS = {"id", "title", "doc", "audience"}

MAX_ARCHIVE_BYTES = 200 * 1024 * 1024
MAX_JSON_BYTES = 1024 * 1024
MAX_DOC_BYTES = 200 * 1024
MAX_STEPS = 50
MAX_GUIDES = 20
MAX_REFS = 30


class PathArchiveError(ValueError):
    """The archive can't be read at all. Message is for people."""


@dataclass
class ParsedPath:
    key: str
    meta: dict
    steps: list[dict] = field(default_factory=list)
    guides: list[dict] = field(default_factory=list)
    docs: dict[str, str] = field(default_factory=dict)   # file name -> Markdown
    errors: list[str] = field(default_factory=list)


# ------------------------------------------------------------ small checks

def _text(value, name: str, low: int, high: int, errors: list[str], where: str, required: bool = True) -> None:
    if value is None:
        if required:
            errors.append(f"{where}: {name} is missing")
        return
    if not isinstance(value, str) or not (low <= len(value) <= high):
        errors.append(f"{where}: {name} must be text, {low} to {high} characters")


def _slug(value, name: str, errors: list[str], where: str) -> bool:
    if not isinstance(value, str) or not SLUG.match(value) or len(value) > 64:
        errors.append(f"{where}: {name} must be lowercase words joined by dashes")
        return False
    return True


def _refs(value, name: str, errors: list[str], where: str) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, list) or len(value) > MAX_REFS:
        errors.append(f"{where}: {name} must be a list of pack ids (at most {MAX_REFS})")
        return []
    good = []
    for ref in value:
        if not isinstance(ref, str) or not SLUG.match(ref) or len(ref) > 64:
            errors.append(f"{where}: {ref!r} in {name} is not a pack id")
        elif ref not in good:
            good.append(ref)
    return good


def _services(value, errors: list[str], where: str) -> list[dict]:
    """The services a step adds to the team's checked list once it passes.
    {"id": "website", "title": "Website", "address": "192.168.{seat}.80",
     "ports": ["tcp/80"], "from": "grey", "ping": true}"""
    if value is None:
        return []
    if not isinstance(value, list) or len(value) > MAX_SERVICES:
        errors.append(f"{where}: services must be a list (at most {MAX_SERVICES})")
        return []
    good: list[dict] = []
    for n, service in enumerate(value, start=1):
        at = f"{where} service {n}"
        if not isinstance(service, dict):
            errors.append(f"{at}: not a JSON object")
            continue
        extra = set(service) - SERVICE_KEYS
        if extra:
            errors.append(f"{at}: unknown fields {sorted(extra)}")
        ok = _slug(service.get("id"), "id", errors, at)
        _text(service.get("title"), "title", 1, 60, errors, at)
        address = service.get("address")
        if not isinstance(address, str) or not ADDRESS.match(address):
            errors.append(f"{at}: address must be an IPv4 address, {{seat}} allowed (192.168.{{seat}}.80)")
            ok = False
        ports = service.get("ports", [])
        if not isinstance(ports, list) or len(ports) > 10 or not all(
                isinstance(p, str) and PORT.match(p) and 0 < int(PORT.match(p).group(2)) < 65536 for p in ports):
            errors.append(f"{at}: ports must be a list like [\"tcp/80\", \"udp/53\"]")
            ports = []
        source = service.get("from", "grey")
        if source not in SERVICE_FROM:
            errors.append(f"{at}: from must be grey (checked from the range) or inside (from the team's Proxmox)")
        ping = service.get("ping", True)
        if not isinstance(ping, bool):
            errors.append(f"{at}: ping must be true or false")
        if ok:
            good.append({"id": service["id"], "title": service.get("title") or service["id"], "address": address,
                         "ports": list(ports), "from": source, "ping": bool(ping)})
    return good


def _doc(name, files: dict[str, bytes], errors: list[str], where: str) -> str | None:
    """The Markdown file `name` from the path's folder, or None (with an error)."""
    if not isinstance(name, str) or not DOC_NAME.match(name):
        errors.append(f"{where}: doc must be a .md file name in the path's folder, like tier-01.md")
        return None
    blob = files.get(name)
    if blob is None:
        errors.append(f"{where}: {name} is not in the path's folder")
        return None
    if len(blob) > MAX_DOC_BYTES:
        errors.append(f"{where}: {name} is bigger than {MAX_DOC_BYTES // 1024} KB")
        return None
    try:
        return blob.decode("utf-8")
    except UnicodeDecodeError:
        errors.append(f"{where}: {name} is not UTF-8 text")
        return None


def _release_errors(meta: dict, where: str) -> list[str]:
    errors: list[str] = []
    _text(meta.get("publisher"), "publisher", 1, 80, errors, where, required=False)
    if meta.get("license") is not None and meta["license"] not in LICENSES:
        errors.append(f"{where}: license must be one of {sorted(LICENSES)}")
    released = meta.get("released")
    if released is not None and not (isinstance(released, str) and DATE.match(released)):
        errors.append(f"{where}: released must be a date like 2026-12-11")
    authors = meta.get("authors")
    if authors is not None and (not isinstance(authors, list) or not all(isinstance(a, str) for a in authors)):
        errors.append(f"{where}: authors must be a list of text")
    changes = meta.get("changes")
    if changes is None:
        return errors
    if not isinstance(changes, list) or not 1 <= len(changes) <= 100:
        return errors + [f"{where}: changes must be a list of 1 to 100 entries"]
    for change in changes:
        if (not isinstance(change, dict) or set(change) != {"version", "date", "notes"}
                or not isinstance(change["version"], str) or not VERSION.match(change["version"])
                or not isinstance(change["date"], str) or not DATE.match(change["date"])):
            return errors + [f"{where}: each entry in changes needs version (1.0.0), date (2026-12-11) and notes"]
        _text(change["notes"], f"changes {change['version']} notes", 1, 300, errors, where)
    if isinstance(meta.get("version"), str) and changes[0]["version"] != meta["version"]:
        errors.append(f"{where}: changes must start with this version ({meta['version']})")
    return errors


# ------------------------------------------------------------ one path

def check_path(meta, folder: str, files: dict[str, bytes]) -> ParsedPath:
    """Check paths/<folder>/path.json. files: the folder's files by name."""
    where = f"paths/{folder}/path.json"
    parsed = ParsedPath(key=folder, meta=meta if isinstance(meta, dict) else {})
    errors = parsed.errors
    if not isinstance(meta, dict):
        errors.append(f"{where}: not a JSON object")
        return parsed
    extra = set(meta) - PATH_KEYS
    if extra:
        errors.append(f"{where}: unknown fields {sorted(extra)}")
    if meta.get("schema") != 1:
        errors.append(f"{where}: schema must be 1 (this ForgeRange reads path format 1)")
    if _slug(meta.get("id"), "id", errors, where) and meta["id"] != folder:
        errors.append(f"{where}: id {meta['id']!r} does not match the folder {folder!r}")
    _text(meta.get("title"), "title", 1, 80, errors, where)
    _text(meta.get("summary"), "summary", 1, 400, errors, where)
    if not isinstance(meta.get("version"), str) or not VERSION.match(meta["version"]):
        errors.append(f"{where}: version must look like 1.0.0")
    if meta.get("unit", "team") not in UNITS:
        errors.append(f"{where}: unit must be team or student")
    errors += _release_errors(meta, where)

    if meta.get("intro") is not None:
        text = _doc(meta["intro"], files, errors, f"{where} intro")
        if text is not None:
            parsed.docs[meta["intro"]] = text

    ids: set[str] = set()
    steps = meta.get("steps")
    if not isinstance(steps, list) or not 1 <= len(steps) <= MAX_STEPS:
        errors.append(f"{where}: steps must be a list of 1 to {MAX_STEPS} steps")
        steps = []
    for n, step in enumerate(steps, start=1):
        at = f"{where} step {n}"
        if not isinstance(step, dict):
            errors.append(f"{at}: not a JSON object")
            continue
        extra = set(step) - STEP_KEYS
        if extra:
            errors.append(f"{at}: unknown fields {sorted(extra)}")
        if _slug(step.get("id"), "id", errors, at):
            if step["id"] in ids:
                errors.append(f"{at}: the id {step['id']!r} is used twice")
            ids.add(step["id"])
        _text(step.get("title"), "title", 1, 80, errors, at)
        _text(step.get("phase"), "phase", 1, 40, errors, at, required=False)
        text = _doc(step.get("doc"), files, errors, at)
        if text is not None:
            parsed.docs[step["doc"]] = text
        parsed.steps.append({
            "id": step.get("id"), "title": step.get("title"), "phase": step.get("phase") or "",
            "doc": step.get("doc"),
            "learn": _refs(step.get("learn"), "learn", errors, at),
            "labs": _refs(step.get("labs"), "labs", errors, at),
            "services": _services(step.get("services"), errors, at),
        })

    guides = meta.get("guides")
    if guides is not None and (not isinstance(guides, list) or len(guides) > MAX_GUIDES):
        errors.append(f"{where}: guides must be a list (at most {MAX_GUIDES})")
        guides = []
    for n, guide in enumerate(guides or [], start=1):
        at = f"{where} guide {n}"
        if not isinstance(guide, dict):
            errors.append(f"{at}: not a JSON object")
            continue
        extra = set(guide) - GUIDE_KEYS
        if extra:
            errors.append(f"{at}: unknown fields {sorted(extra)}")
        if _slug(guide.get("id"), "id", errors, at):
            if guide["id"] in ids:
                errors.append(f"{at}: the id {guide['id']!r} is used twice")
            ids.add(guide["id"])
        _text(guide.get("title"), "title", 1, 80, errors, at)
        audience = guide.get("audience", "everyone")
        if audience not in AUDIENCES:
            errors.append(f"{at}: audience must be everyone or teachers")
        text = _doc(guide.get("doc"), files, errors, at)
        if text is not None:
            parsed.docs[guide["doc"]] = text
        parsed.guides.append({"id": guide.get("id"), "title": guide.get("title"), "doc": guide.get("doc"),
                              "audience": audience})
    return parsed


# ------------------------------------------------------------ a whole archive

def _archive_files(data: bytes) -> dict[str, bytes]:
    """Every file under paths/, paths from the repo root. GitHub zips wrap
    the repo in one folder (learn-v1.0.0/); that is dropped."""
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as error:
        raise PathArchiveError("That is not a zip file.") from error
    infos = [i for i in archive.infolist() if not i.is_dir()]
    if sum(i.file_size for i in infos) > MAX_ARCHIVE_BYTES:
        raise PathArchiveError("The zip unpacks to more than 200 MB.")
    prefix = ""
    for info in infos:
        parts = info.filename.split("/")
        if "paths" in parts[:-1] or "packs" in parts[:-1]:
            name = "paths" if "paths" in parts[:-1] else "packs"
            prefix = "/".join(parts[: parts.index(name)])
            break
    if prefix:
        prefix += "/"
    files: dict[str, bytes] = {}
    for info in infos:
        if not info.filename.startswith(prefix):
            continue
        rel = info.filename[len(prefix):]
        if not rel.startswith("paths/") or ".." in rel.split("/"):
            continue
        limit = MAX_JSON_BYTES if rel.endswith(".json") else MAX_DOC_BYTES
        files[rel] = archive.read(info) if info.file_size <= limit else b"\0" * (limit + 1)
    return files


def read_paths(data: bytes) -> list[ParsedPath]:
    """All paths in a learn repo archive, each with its errors (if any).
    An archive with no paths/ folder holds no paths: an empty list."""
    files = _archive_files(data)
    folders = sorted({rel.split("/")[1] for rel in files if rel.count("/") == 2})
    found: list[ParsedPath] = []
    for folder in folders:
        local = {rel.split("/", 2)[2]: blob for rel, blob in files.items()
                 if rel.startswith(f"paths/{folder}/") and rel.count("/") == 2}
        if "path.json" not in local:
            continue  # a folder of notes, not a path
        raw = local["path.json"]
        try:
            meta = json.loads(raw) if len(raw) <= MAX_JSON_BYTES else None
        except ValueError:
            meta = None
        if meta is None:
            found.append(ParsedPath(key=folder, meta={}, errors=[f"paths/{folder}/path.json: not readable JSON"]))
            continue
        found.append(check_path(meta, folder, local))
    return found
