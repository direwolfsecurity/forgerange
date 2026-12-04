"""Check a catalog against what is loaded, then apply it.

check(): fetch (or take uploaded files), parse, compare with the database,
save the parsed catalog to a work file and log a 'checked' sync with a
summary of what would change. Nothing in the catalog tables changes yet.

apply(): load that work file into framework_items and framework_links.
Items are never deleted. One that is no longer in the catalog keeps its
row with in_latest = false, so content mapped to it keeps working.
"""

from __future__ import annotations

import gzip
import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import case, delete, func, insert, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.models.framework import Framework
from app.models.framework_catalog import FrameworkItem, FrameworkLink, FrameworkSync

from . import custom
from .catalog import Catalog, CatalogError
from .sources import SOURCES

SAMPLE_SIZE = 25
CHUNK = 1000


def work_dir() -> Path:
    """Parsed catalogs wait here between check and apply. Not a web folder."""
    base = os.getenv("FORGERANGE_WORK_DIR") or os.path.join(tempfile.gettempdir(), "forgerange-work")
    path = Path(base) / "framework-syncs"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _work_file(sync_id: UUID) -> Path:
    return work_dir() / f"{sync_id}.json.gz"


def is_custom(framework: Framework) -> bool:
    """A framework an admin made and fills from a CSV (services/frameworks/custom.py)."""
    return framework.type == "custom" and bool((framework.metadata_json or {}).get("csv_catalog"))


def get_framework(db: Session, key: str) -> Framework:
    framework = db.query(Framework).filter(Framework.key == key).one_or_none()
    if key in SOURCES:
        if framework is None:
            raise HTTPException(status_code=409, detail=f"The {key} framework row is missing. Apply migration 019.")
        return framework
    if framework is None or not is_custom(framework):
        raise HTTPException(status_code=404, detail=f"No catalog called {key!r}")
    return framework


def _sample(items) -> list[dict]:
    return [{"id": i.external_id, "name": i.name, "kind": i.kind} for i in list(items)[:SAMPLE_SIZE]]


def compare(db: Session, framework: Framework, catalog: Catalog) -> dict:
    """What applying this catalog would change."""
    rows = db.execute(
        select(FrameworkItem.external_id, FrameworkItem.fingerprint, FrameworkItem.in_latest,
               FrameworkItem.deprecated, FrameworkItem.revoked, FrameworkItem.name, FrameworkItem.kind)
        .where(FrameworkItem.framework_id == framework.id)
    ).all()
    loaded = {r.external_id: r for r in rows}

    added, changed, retired = [], [], []
    unchanged = 0
    for item in catalog.items.values():
        old = loaded.get(item.external_id)
        if old is None:
            added.append(item)
        elif old.fingerprint != item.fingerprint() or not old.in_latest:
            changed.append(item)
            if item.retired and not (old.deprecated or old.revoked):
                retired.append(item)
        else:
            unchanged += 1
    gone = [r for r in rows if r.in_latest and r.external_id not in catalog.items]

    kinds: dict[str, int] = {}
    for item in catalog.items.values():
        if not item.retired:
            kinds[item.kind] = kinds.get(item.kind, 0) + 1

    return {
        "version_from": framework.version,
        "version_to": catalog.version,
        "items": len(catalog.items),
        "links": len(catalog.links),
        "kinds": dict(sorted(kinds.items())),
        "added": len(added),
        "changed": len(changed),
        "unchanged": unchanged,
        "retired": len(retired),
        "gone": len(gone),
        "first_load": not loaded,
        "samples": {
            "added": _sample(added),
            "changed": _sample(changed),
            "retired": _sample(retired),
            "gone": [{"id": r.external_id, "name": r.name, "kind": r.kind} for r in gone[:SAMPLE_SIZE]],
        },
    }


def _replace_open_checks(db: Session, framework: Framework) -> None:
    old = db.query(FrameworkSync).filter(
        FrameworkSync.framework_id == framework.id, FrameworkSync.status == "checked"
    ).all()
    for sync in old:
        sync.status = "replaced"
        _work_file(sync.id).unlink(missing_ok=True)


def check(
    db: Session,
    key: str,
    user_id: UUID | None,
    files: dict[str, bytes] | None = None,
) -> FrameworkSync:
    """Fetch (files=None) or read uploaded files, and log what would change."""
    framework = get_framework(db, key)
    source = SOURCES.get(key)
    if source is None and files is None:
        raise HTTPException(status_code=422, detail="This framework comes from your own CSV file. Upload it.")
    origin = "online" if files is None else "upload"
    detail = source.where if files is None else ", ".join(sorted(files))[:500]
    try:
        if files is None:
            files = source.fetch()
        catalog = source.parse(files) if source else custom.parse(key, files)
        if not catalog.items:
            raise CatalogError("The files held no items.")
    except CatalogError as error:
        sync = FrameworkSync(framework_id=framework.id, user_id=user_id, source=origin,
                             source_detail=detail, status="failed", error=str(error))
        db.add(sync)
        db.commit()
        raise HTTPException(status_code=422, detail=str(error)) from error

    summary = compare(db, framework, catalog)
    _replace_open_checks(db, framework)
    sync = FrameworkSync(framework_id=framework.id, user_id=user_id, source=origin, source_detail=detail,
                         version=catalog.version, status="checked", summary=summary)
    db.add(sync)
    db.flush()
    with gzip.open(_work_file(sync.id), "wt", encoding="utf-8") as handle:
        json.dump(catalog.to_json(), handle)
    db.commit()
    db.refresh(sync)
    return sync


def _upsert_items(db: Session, framework: Framework, catalog: Catalog) -> None:
    rows = [
        {
            "framework_id": framework.id,
            "external_id": item.external_id,
            "kind": item.kind,
            "name": item.name,
            "description": item.description,
            "url": item.url,
            "parent_external_id": item.parent,
            "platforms": item.platforms,
            "domains": item.domains,
            "deprecated": item.deprecated,
            "revoked": item.revoked,
            "in_latest": True,
            "extra": item.extra,
            "fingerprint": item.fingerprint(),
            "first_version": catalog.version,
            "last_version": catalog.version,
        }
        for item in catalog.items.values()
    ]
    for start in range(0, len(rows), CHUNK):
        statement = pg_insert(FrameworkItem).values(rows[start:start + CHUNK])
        new = statement.excluded
        statement = statement.on_conflict_do_update(
            constraint="framework_items_framework_external_key",
            set_={
                "kind": new.kind,
                "name": new.name,
                "description": new.description,
                "url": new.url,
                "parent_external_id": new.parent_external_id,
                "platforms": new.platforms,
                "domains": new.domains,
                "deprecated": new.deprecated,
                "revoked": new.revoked,
                "in_latest": True,
                "extra": new.extra,
                "last_version": new.last_version,
                "updated_at": case(
                    (FrameworkItem.fingerprint != new.fingerprint, func.now()),
                    (FrameworkItem.in_latest.is_(False), func.now()),
                    else_=FrameworkItem.updated_at,
                ),
                "fingerprint": new.fingerprint,
            },
        )
        db.execute(statement)


def _replace_links(db: Session, framework: Framework, catalog: Catalog) -> None:
    db.execute(delete(FrameworkLink).where(FrameworkLink.framework_id == framework.id))
    rows = [
        {"framework_id": framework.id, "from_external_id": l.from_id, "kind": l.kind, "to_ref": l.to_ref, "note": l.note}
        for l in catalog.links.values()
    ]
    for start in range(0, len(rows), CHUNK):
        db.execute(insert(FrameworkLink), rows[start:start + CHUNK])


def apply(db: Session, sync_id: UUID) -> FrameworkSync:
    sync = db.get(FrameworkSync, sync_id)
    if sync is None:
        raise HTTPException(status_code=404, detail="No such check")
    if sync.status != "checked":
        raise HTTPException(status_code=409, detail=f"This check is {sync.status}. Check again first.")
    path = _work_file(sync.id)
    if not path.is_file():
        raise HTTPException(status_code=409, detail="This check's files are gone (server restart?). Check again.")
    with gzip.open(path, "rt", encoding="utf-8") as handle:
        catalog = Catalog.from_json(json.load(handle))
    framework = db.get(Framework, sync.framework_id)

    _upsert_items(db, framework, catalog)
    db.execute(
        update(FrameworkItem)
        .where(FrameworkItem.framework_id == framework.id,
               FrameworkItem.in_latest.is_(True),
               FrameworkItem.external_id.not_in(list(catalog.items)))
        .values(in_latest=False, updated_at=func.now())
    )
    _replace_links(db, framework, catalog)

    now = datetime.now(timezone.utc)
    framework.version = catalog.version
    meta = dict(framework.metadata_json or {})
    meta["catalog"] = {"applied_at": now.isoformat(), "sync_id": str(sync.id), "items": len(catalog.items),
                       "links": len(catalog.links)}
    framework.metadata_json = meta
    sync.status = "applied"
    sync.applied_at = now
    db.commit()
    path.unlink(missing_ok=True)
    db.refresh(sync)
    return sync
