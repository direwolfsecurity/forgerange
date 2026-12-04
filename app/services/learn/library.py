"""The Content library: find releases of the learn repo, preview a release
(or an uploaded zip) against what is loaded, load the chosen packs.

Like the framework Sync button this is two steps: preview keeps the zip
in a work file under a token; load reads it from there.
"""

from __future__ import annotations

import os
import re
import shutil
import tempfile
import uuid
from datetime import date, datetime, timezone
from pathlib import Path

import requests
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.models.framework import Framework
from app.models.framework_catalog import FrameworkItem
from app.models.learn import ContentPack, ContentPackFramework

from .packs import MAX_ARCHIVE_BYTES, ArchiveError, ParsedPack, read_archive, version_tuple

TIMEOUT_SECONDS = 60
TOKEN = re.compile(r"^[0-9a-f]{32}$")
REF = re.compile(r"^[A-Za-z0-9._/-]{1,100}$")


def _work_dir() -> Path:
    base = os.getenv("FORGERANGE_WORK_DIR") or os.path.join(tempfile.gettempdir(), "forgerange-work")
    path = Path(base) / "learn-previews"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _get(url: str) -> requests.Response:
    try:
        response = requests.get(url, timeout=TIMEOUT_SECONDS, headers={"User-Agent": "ForgeRange content library"})
    except requests.RequestException as error:
        raise HTTPException(
            status_code=502,
            detail=f"Could not reach GitHub ({error.__class__.__name__}). Offline? Upload the release zip instead.",
        ) from error
    return response


def releases() -> list[dict]:
    """The learn repo's tags, newest first, plus its main branch."""
    repo = settings.LEARN_REPO
    response = _get(f"https://api.github.com/repos/{repo}/tags?per_page=100")
    if response.status_code != 200:
        raise HTTPException(status_code=502, detail=f"GitHub answered {response.status_code} for {repo}'s releases.")
    tags = [t["name"] for t in response.json() if isinstance(t, dict) and t.get("name")]
    tags.sort(key=lambda name: version_tuple(name.lstrip("v")), reverse=True)
    out = [{"ref": f"tags/{name}", "label": name, "kind": "release"} for name in tags]
    out.append({"ref": "heads/main", "label": "main (newest, not a release)", "kind": "branch"})
    out += _test_branches(repo)
    return out


def _test_branches(repo: str) -> list[dict]:
    """Other branches, so a teacher can try new packs before merging them
    into main. Optional: if GitHub won't list them, just main and tags."""
    response = _get(f"https://api.github.com/repos/{repo}/branches?per_page=100")
    if response.status_code != 200:
        return []
    names = sorted(b["name"] for b in response.json() if isinstance(b, dict) and isinstance(b.get("name"), str))
    return [{"ref": f"heads/{name}", "label": f"{name} (branch, for testing)", "kind": "branch"}
            for name in names if name != "main" and REF.match(f"heads/{name}") and ".." not in name]


def download(ref: str) -> bytes:
    if not REF.match(ref) or not ref.startswith(("tags/", "heads/")) or ".." in ref:
        raise HTTPException(status_code=422, detail="Pick a release from the list.")
    response = _get(f"https://codeload.github.com/{settings.LEARN_REPO}/zip/refs/{ref}")
    if response.status_code != 200:
        raise HTTPException(status_code=502, detail=f"GitHub answered {response.status_code} for {ref}.")
    if len(response.content) > MAX_ARCHIVE_BYTES:
        raise HTTPException(status_code=413, detail="That release is too big.")
    return response.content


def _known_refs(db: Session, refs: set[str]) -> set[str]:
    by_key: dict[str, set[str]] = {}
    for ref in refs:
        key, _, ext = ref.partition(":")
        by_key.setdefault(key, set()).add(ext)
    known: set[str] = set()
    for key, ids in by_key.items():
        rows = db.execute(
            select(FrameworkItem.external_id)
            .join(Framework, Framework.id == FrameworkItem.framework_id)
            .where(Framework.key == key, FrameworkItem.external_id.in_(list(ids)))
        ).scalars()
        known |= {f"{key}:{ext}" for ext in rows}
    return known


def _all_refs(pack: ParsedPack) -> set[str]:
    refs = set(pack.frameworks)
    for item in pack.items:
        refs |= set(item.get("frameworks") or [])
    return refs


def _changes_since(pack: ParsedPack, loaded_version: str | None) -> list[dict]:
    if pack.errors:
        return []
    changes = pack.meta.get("changes") or []
    if loaded_version is None:
        return changes[:5]
    old = version_tuple(loaded_version)
    return [c for c in changes if version_tuple(c["version"]) > old][:20]


def preview(db: Session, data: bytes, source: str, source_ref: str) -> dict:
    """What this archive holds, compared with what is loaded."""
    try:
        packs = read_archive(data)
    except ArchiveError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error

    loaded = {p.pack_key: p for p in db.query(ContentPack).all()}
    all_refs: set[str] = set()
    for pack in packs:
        all_refs |= _all_refs(pack)
    known = _known_refs(db, all_refs) if all_refs else set()
    any_catalog = db.query(FrameworkItem.id).first() is not None

    rows = []
    for pack in packs:
        current = loaded.get(pack.key)
        if pack.errors:
            status = "invalid"
        elif current is None:
            status = "new"
        else:
            new, old = version_tuple(pack.meta["version"]), version_tuple(current.version)
            status = "update" if new > old else "same" if new == old else "older"
        unknown = sorted(_all_refs(pack) - known) if any_catalog else []
        rows.append({
            "key": pack.key,
            "title": pack.meta.get("title") or pack.key,
            "type": pack.meta.get("type"),
            "version": pack.meta.get("version"),
            "publisher": pack.meta.get("publisher") if isinstance(pack.meta.get("publisher"), str) else None,
            "released": pack.meta.get("released") if not pack.errors else None,
            # What changed since the loaded version (all of it for a new pack).
            "changes": _changes_since(pack, current.version if current else None),
            "loaded_version": current.version if current else None,
            "loaded_active": current.active if current else None,
            "items": len(pack.items),
            "status": status,
            "errors": pack.errors[:20],
            "unknown_refs": unknown[:20],
        })

    token = uuid.uuid4().hex
    (_work_dir() / f"{token}.zip").write_bytes(data)
    return {"token": token, "source": source, "source_ref": source_ref, "packs": rows}


def _store_images(pack: ParsedPack, version: str) -> dict[str, str]:
    """Save the pack's pictures under uploads/learn/<pack>/<version>/ and
    return image path -> URL. Old versions' pictures are removed."""
    root = Path(settings.UPLOAD_DIR) / "learn" / pack.key
    target = root / version
    if root.is_dir():
        for old in root.iterdir():
            if old.name != version:
                shutil.rmtree(old, ignore_errors=True)
    urls: dict[str, str] = {}
    for rel, blob in pack.images.items():
        path = target / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(blob)
        urls[rel] = f"/uploads/learn/{pack.key}/{version}/{rel}"
    return urls


def load(db: Session, token: str, keys: list[str], source: str, source_ref: str, user_id) -> list[ContentPack]:
    if not TOKEN.match(token or ""):
        raise HTTPException(status_code=422, detail="Bad preview token.")
    path = _work_dir() / f"{token}.zip"
    if not path.is_file():
        raise HTTPException(status_code=409, detail="This preview is gone (server restart?). Check again.")
    packs = {p.key: p for p in read_archive(path.read_bytes())}
    missing = [k for k in keys if k not in packs]
    broken = [k for k in keys if k in packs and packs[k].errors]
    if missing or broken:
        raise HTTPException(status_code=422, detail=f"Can't load: {', '.join(missing + broken)}")

    now = datetime.now(timezone.utc)
    loaded: list[ContentPack] = []
    for key in keys:
        pack = packs[key]
        meta = pack.meta
        urls = _store_images(pack, meta["version"])
        items = []
        for item in pack.items:
            item = dict(item)
            if item.get("image"):
                item["image"] = urls[item["image"]]
            items.append(item)
        row = db.query(ContentPack).filter(ContentPack.pack_key == key).one_or_none()
        if row is None:
            row = ContentPack(pack_key=key)
            db.add(row)
        row.type = meta["type"]
        row.title = meta["title"]
        row.summary = meta["summary"]
        row.version = meta["version"]
        row.level = meta["level"]
        row.minutes = meta["minutes"]
        row.language = meta.get("language") or "en"
        row.frameworks = list(meta.get("frameworks") or [])
        row.tags = list(meta.get("tags") or [])
        row.authors = list(meta.get("authors") or [])
        row.publisher = meta.get("publisher") or ""
        row.license = meta.get("license") or ""
        row.released = date.fromisoformat(meta["released"]) if meta.get("released") else None
        row.changes = list(meta.get("changes") or [])
        row.items = items
        row.settings = dict(pack.settings)
        row.item_count = len(items)
        row.source = source
        row.source_ref = source_ref[:200]
        row.active = True
        row.loaded_by = user_id
        row.loaded_at = now
        db.flush()
        db.query(ContentPackFramework).filter(ContentPackFramework.content_pack_id == row.id).delete()
        mapping = {(ref, "") for ref in row.frameworks}
        for item in items:
            mapping |= {(ref, item["id"]) for ref in item.get("frameworks") or []}
        for ref, card_id in sorted(mapping):
            db.add(ContentPackFramework(content_pack_id=row.id, ref=ref, card_id=card_id))
        loaded.append(row)
    db.commit()
    path.unlink(missing_ok=True)
    for row in loaded:
        db.refresh(row)
    return loaded
