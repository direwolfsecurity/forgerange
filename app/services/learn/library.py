"""The Content library: find releases of the learn repo, preview a release
(or an uploaded zip) against what is loaded, load the chosen packs.

Sources: the server's default learn repo (FORGERANGE_LEARN_REPO), the
default labs repo for Practice labs (FORGERANGE_LABS_REPO), plus any
public GitHub repos an admin adds on the page (learn_sources, migration
023). A pack loaded from GitHub remembers its repo in source_ref
("owner/name@tags/v1.0.0"; older rows have just the ref and came from the
default repo). A pack id loaded from one repo is never replaced from
another: a teacher's fork also holds Dire Wolf's packs, and those keep
coming from Dire Wolf.

Like the framework Sync button this is two steps: preview keeps the zip
in a work file under a token; load reads it from there.
"""

from __future__ import annotations

import json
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
from app.models.learn import ContentPack, ContentPackFramework, LearnSource

from .packs import MAX_ARCHIVE_BYTES, ArchiveError, ParsedPack, read_archive, version_tuple

TIMEOUT_SECONDS = 60
PREVIEW_KEEP_SECONDS = 24 * 3600  # an unloaded preview's zip is deleted after a day
TOKEN = re.compile(r"^[0-9a-f]{32}$")
REF = re.compile(r"^[A-Za-z0-9._/-]{1,100}$")
REPO = re.compile(r"^[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9._-]{1,100}$")
MAX_SOURCES = 20


def _work_dir() -> Path:
    base = os.getenv("FORGERANGE_WORK_DIR") or os.path.join(tempfile.gettempdir(), "forgerange-work")
    path = Path(base) / "learn-previews"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _clean_work_dir() -> None:
    """Previews nobody loaded leave a zip behind; delete the old ones."""
    cutoff = datetime.now(timezone.utc).timestamp() - PREVIEW_KEEP_SECONDS
    for path in _work_dir().iterdir():
        try:
            if path.is_file() and path.stat().st_mtime < cutoff:
                path.unlink()
        except OSError:
            pass


def _get(url: str) -> requests.Response:
    try:
        response = requests.get(url, timeout=TIMEOUT_SECONDS, headers={"User-Agent": "ForgeRange content library"})
    except requests.RequestException as error:
        raise HTTPException(
            status_code=502,
            detail=f"Could not reach GitHub ({error.__class__.__name__}). Offline? Upload the release zip instead.",
        ) from error
    return response


# ------------------------------------------------------------ sources

def default_repo() -> str:
    return settings.LEARN_REPO


def built_in_repos() -> list[str]:
    """The learn repo, then the labs repo (Practice labs) unless it is turned off or the same."""
    repos = [default_repo()]
    labs = (settings.LABS_REPO or "").strip()
    if labs and labs.lower() != default_repo().lower():
        repos.append(labs)
    return repos


def sources(db: Session) -> list[dict]:
    """The built-in repos first, then the ones an admin added, oldest first."""
    rows = db.query(LearnSource).order_by(LearnSource.added_at.asc(), LearnSource.repo.asc()).all()
    built_in = built_in_repos()
    out = [{"repo": repo, "default": True, "added_at": None} for repo in built_in]
    taken = {repo.lower() for repo in built_in}
    out += [{"repo": r.repo, "default": False, "added_at": r.added_at} for r in rows
            if r.repo.lower() not in taken]
    return out


def clean_repo(text: str) -> str:
    """owner/name from "owner/name", "https://github.com/owner/name" or "...name.git"."""
    repo = (text or "").strip()
    for prefix in ("https://", "http://"):
        if repo.lower().startswith(prefix):
            repo = repo[len(prefix):]
    if repo.lower().startswith("www."):
        repo = repo[4:]
    if repo.lower().startswith("github.com/"):
        repo = repo[len("github.com/"):]
    repo = repo.strip("/")
    if repo.endswith(".git"):
        repo = repo[:-4]
    parts = repo.split("/")
    repo = "/".join(parts[:2]) if len(parts) >= 2 else repo
    if not REPO.match(repo) or ".." in repo:
        raise HTTPException(status_code=422, detail="Type a GitHub repo as owner/name, like myschool/learn.")
    return repo


def known_repo(db: Session, repo: str | None) -> str:
    """The source a request names (or the default). Only listed sources can be read."""
    if not repo:
        return default_repo()
    for source in sources(db):
        if source["repo"].lower() == repo.lower():
            return source["repo"]
    raise HTTPException(status_code=404, detail=f"{repo} is not one of this server's sources. Add it first.")


def add_source(db: Session, text: str, user_id) -> dict:
    repo = clean_repo(text)
    have = sources(db)
    if any(s["repo"].lower() == repo.lower() for s in have):
        raise HTTPException(status_code=409, detail=f"{repo} is already a source.")
    if len(have) > MAX_SOURCES:
        raise HTTPException(status_code=409, detail=f"At most {MAX_SOURCES} sources. Remove one first.")
    response = _get(f"https://api.github.com/repos/{repo}")
    if response.status_code == 404:
        raise HTTPException(status_code=422, detail=f"GitHub has no public repo {repo}. Check the name, and that "
                                                    "the repo is public (ForgeRange downloads without a login).")
    if response.status_code != 200:
        raise HTTPException(status_code=502, detail=f"GitHub answered {response.status_code} for {repo}.")
    info = response.json() if isinstance(response.json(), dict) else {}
    if info.get("private"):
        raise HTTPException(status_code=422, detail=f"{repo} is private. ForgeRange can only read public repos.")
    repo = info.get("full_name") if isinstance(info.get("full_name"), str) and REPO.match(info["full_name"]) else repo
    row = LearnSource(repo=repo, added_by=user_id)
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"repo": row.repo, "default": False, "added_at": row.added_at}


def remove_source(db: Session, repo: str) -> None:
    """Packs already loaded from it stay loaded (and keep their progress)."""
    if repo.lower() in {r.lower() for r in built_in_repos()}:
        raise HTTPException(status_code=409, detail="A built-in repo can't be removed. "
                                                    "Change FORGERANGE_LEARN_REPO or FORGERANGE_LABS_REPO for that.")
    row = next((r for r in db.query(LearnSource).all() if r.repo.lower() == repo.lower()), None)
    if row is None:
        raise HTTPException(status_code=404, detail=f"{repo} is not a source.")
    db.delete(row)
    db.commit()


def origin(pack: ContentPack) -> str | None:
    """The repo a loaded pack came from, or None (an uploaded zip)."""
    if pack.source != "github":
        return None
    ref = pack.source_ref or ""
    return ref.split("@", 1)[0] if "@" in ref else default_repo()


# ------------------------------------------------------------ releases

def releases(repo: str | None = None) -> list[dict]:
    """A repo's tags, newest first, plus its main branch and other branches."""
    repo = repo or default_repo()
    response = _get(f"https://api.github.com/repos/{repo}/tags?per_page=100")
    if response.status_code != 200:
        raise HTTPException(status_code=502, detail=f"GitHub answered {response.status_code} for {repo}'s releases.")
    tags = [t["name"] for t in response.json() if isinstance(t, dict) and t.get("name")]
    tags.sort(key=lambda name: version_tuple(name.lstrip("v")), reverse=True)
    out = [{"ref": f"tags/{name}", "label": name, "kind": "release"} for name in tags]
    out.append({"ref": "heads/main", "label": "main (newest, not a release)", "kind": "branch"})
    out += _test_branches(repo)
    return out


def latest_ref(repo: str | None = None) -> str:
    """The newest release tag, or main when the repo has no tags yet.
    One GitHub call (tags only), so checking every repo stays cheap."""
    repo = repo or default_repo()
    response = _get(f"https://api.github.com/repos/{repo}/tags?per_page=100")
    if response.status_code != 200:
        raise HTTPException(status_code=502, detail=f"GitHub answered {response.status_code} for {repo}'s releases.")
    tags = [t["name"] for t in response.json() if isinstance(t, dict) and t.get("name")]
    tags = [name for name in tags if REF.match(f"tags/{name}") and ".." not in name]
    if not tags:
        return "heads/main"
    return "tags/" + max(tags, key=lambda name: version_tuple(name.lstrip("v")))


def check_latest(db: Session) -> dict:
    """Check the newest release of every source repo. A repo GitHub won't
    answer for is listed under errors; the others still come back."""
    previews, errors = [], []
    for row in sources(db):
        repo = row["repo"]
        try:
            ref = latest_ref(repo)
            previews.append(preview(db, download(ref, repo), "github", f"{repo}@{ref}"))
        except HTTPException as error:
            errors.append({"repo": repo, "detail": str(error.detail)})
    return {"previews": previews, "errors": errors}


def _test_branches(repo: str) -> list[dict]:
    """Other branches, so a teacher can try new packs before merging them
    into main. Optional: if GitHub won't list them, just main and tags."""
    response = _get(f"https://api.github.com/repos/{repo}/branches?per_page=100")
    if response.status_code != 200:
        return []
    names = sorted(b["name"] for b in response.json() if isinstance(b, dict) and isinstance(b.get("name"), str))
    return [{"ref": f"heads/{name}", "label": f"{name} (branch, for testing)", "kind": "branch"}
            for name in names if name != "main" and REF.match(f"heads/{name}") and ".." not in name]


def download(ref: str, repo: str | None = None) -> bytes:
    if not REF.match(ref) or not ref.startswith(("tags/", "heads/")) or ".." in ref:
        raise HTTPException(status_code=422, detail="Pick a release from the list.")
    repo = repo or default_repo()
    response = _get(f"https://codeload.github.com/{repo}/zip/refs/{ref}")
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

    from_repo = source_ref.split("@", 1)[0] if source == "github" and "@" in source_ref else None
    rows = []
    for pack in packs:
        current = loaded.get(pack.key)
        current_repo = origin(current) if current else None
        if pack.errors:
            status = "invalid"
        elif current is not None and _other_repo(from_repo, current_repo):
            status = "elsewhere"   # this id came from another repo: leave it alone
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
            "loaded_from": current_repo if current else None,
            "items": len(pack.items),
            "status": status,
            "errors": pack.errors[:20],
            "unknown_refs": unknown[:20],
        })

    _clean_work_dir()
    token = uuid.uuid4().hex
    (_work_dir() / f"{token}.zip").write_bytes(data)
    (_work_dir() / f"{token}.json").write_text(json.dumps({"source": source, "source_ref": source_ref}))
    return {"token": token, "source": source, "source_ref": source_ref, "packs": rows}


def _other_repo(new: str | None, old: str | None) -> bool:
    """Loading from repo `new` over a pack from repo `old`. Uploads (None) are
    the offline way in, so they may replace any pack, as before."""
    return new is not None and old is not None and new.lower() != old.lower()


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
    saved = _work_dir() / f"{token}.json"
    if saved.is_file():  # what the preview was made from, not what the browser says
        meta_file = json.loads(saved.read_text())
        source, source_ref = meta_file["source"], meta_file["source_ref"]
    packs = {p.key: p for p in read_archive(path.read_bytes())}
    missing = [k for k in keys if k not in packs]
    broken = [k for k in keys if k in packs and packs[k].errors]
    if missing or broken:
        raise HTTPException(status_code=422, detail=f"Can't load: {', '.join(missing + broken)}")
    from_repo = source_ref.split("@", 1)[0] if source == "github" and "@" in source_ref else None
    current = {p.pack_key: p for p in db.query(ContentPack).filter(ContentPack.pack_key.in_(keys))}
    taken = [k for k in keys if k in current and _other_repo(from_repo, origin(current[k]))]
    if taken:
        raise HTTPException(status_code=409, detail="Already loaded from another repo, so not replaced: "
                                                    + ", ".join(f"{k} ({origin(current[k])})" for k in taken))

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
    # The preview's zip stays (for a day, see _clean_work_dir), so the page
    # can load more packs from the same check without checking again.
    for row in loaded:
        db.refresh(row)
    return loaded
