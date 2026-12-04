# app/routes/framework_catalogs.py
#
# MITRE catalogs (migration 019): see what is loaded, browse it, and the
# Sync button: check online (or upload files when offline), see what would
# change, then apply.
#
# Your own frameworks (a state task list, a course outline) live here too:
# an admin adds one with a key and a name, then uploads a CSV of its items
# (services/frameworks/custom.py). Packs map to them as <key>:<id>.
#
# Who may do what:
#   - browse and look up items: content:read (instructors, admins)
#   - check and apply: frameworks:sync (admins, super admin). The catalogs
#     are server-wide.

from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.capabilities import has_capability, resolve_nav_capabilities
from app.core.policies import assert_has_capability
from app.core.security import get_current_user
from app.db import get_db
from app.models import User
from app.models.experience_framework import ExperienceFramework
from app.models.framework import Framework
from app.models.framework_catalog import FrameworkItem, FrameworkLink, FrameworkSync
from app.schemas.framework_catalogs import (
    CatalogListOut,
    CatalogOut,
    CustomFrameworkIn,
    ItemDetailOut,
    ItemOut,
    ItemPageOut,
    LinkOut,
    LookupOut,
    SyncOut,
)
from app.services.frameworks import custom
from app.services.frameworks import sync as catalog_sync
from app.services.frameworks.fetch import MAX_BYTES, unzip_all
from app.services.frameworks.catalog import CatalogError
from app.services.frameworks.sources import SOURCES

router = APIRouter(prefix="/api/frameworks", tags=["Frameworks"])

MAX_LINKS = 300
MAX_UPLOAD_FILES = 10


def _can_read(user) -> None:
    assert_has_capability(user=user, capability="content:read", org_id=getattr(user, "org_id", None))


def _can_sync(user) -> None:
    assert_has_capability(user=user, capability="frameworks:sync", org_id=getattr(user, "org_id", None))


def _sync_out(db: Session, sync: FrameworkSync, key: str | None = None) -> SyncOut:
    if key is None:
        key = db.get(Framework, sync.framework_id).key
    by = db.get(User, sync.user_id).username if sync.user_id else None
    return SyncOut(
        id=sync.id, framework_key=key, source=sync.source, source_detail=sync.source_detail,
        version=sync.version, status=sync.status, summary=sync.summary or {}, error=sync.error,
        created_at=sync.created_at, applied_at=sync.applied_at, by=by,
    )


def _item_out(key: str, item: FrameworkItem) -> ItemOut:
    return ItemOut(
        ref=f"{key}:{item.external_id}", external_id=item.external_id, kind=item.kind, name=item.name,
        url=item.url, parent=item.parent_external_id, platforms=item.platforms or [], domains=item.domains or [],
        deprecated=item.deprecated, revoked=item.revoked, in_latest=item.in_latest,
    )


def _latest(db: Session, framework: Framework, status: str) -> FrameworkSync | None:
    return (
        db.query(FrameworkSync)
        .filter(FrameworkSync.framework_id == framework.id, FrameworkSync.status == status)
        .order_by(FrameworkSync.created_at.desc())
        .first()
    )


def _kind_counts(db: Session) -> dict:
    counts: dict = {}
    rows = db.execute(
        select(FrameworkItem.framework_id, FrameworkItem.kind, func.count())
        .where(FrameworkItem.in_latest.is_(True), FrameworkItem.deprecated.is_(False),
               FrameworkItem.revoked.is_(False))
        .group_by(FrameworkItem.framework_id, FrameworkItem.kind)
    ).all()
    for framework_id, kind, count in rows:
        counts.setdefault(framework_id, {})[kind] = count
    return counts


def _catalog_out(db: Session, framework: Framework, kinds: dict) -> CatalogOut:
    source = SOURCES.get(framework.key)
    is_custom = source is None
    applied = _latest(db, framework, "applied")
    pending = _latest(db, framework, "checked")
    failed = _latest(db, framework, "failed")
    if failed and pending and failed.created_at < pending.created_at:
        failed = None
    if failed and applied and failed.created_at < applied.created_at:
        failed = None
    kinds = dict(sorted(kinds.items()))
    return CatalogOut(
        key=framework.key, name=framework.name, description=framework.description, version=framework.version,
        items=sum(kinds.values()), kinds=kinds,
        where="your own CSV file" if is_custom else source.where,
        upload_hint=custom.UPLOAD_HINT if is_custom else source.upload_hint,
        custom=is_custom,
        last_applied_at=applied.applied_at if applied else None,
        pending=_sync_out(db, pending, framework.key) if pending else None,
        last_failed=_sync_out(db, failed, framework.key) if failed else None,
    )


@router.get("/catalogs", response_model=CatalogListOut)
def list_catalogs(db: Session = Depends(get_db), user=Depends(get_current_user)):
    _can_read(user)
    frameworks = {f.key: f for f in db.query(Framework).filter(Framework.key.in_(list(SOURCES))).all()}
    counts = _kind_counts(db)
    out = []
    for key in SOURCES:
        framework = frameworks.get(key)
        if framework is not None:
            out.append(_catalog_out(db, framework, counts.get(framework.id, {})))
    customs = db.query(Framework).filter(Framework.type == "custom").order_by(Framework.name).all()
    for framework in customs:
        if catalog_sync.is_custom(framework):
            out.append(_catalog_out(db, framework, counts.get(framework.id, {})))
    caps = resolve_nav_capabilities(user=user, org_id=getattr(user, "org_id", None))
    return CatalogListOut(catalogs=out, can_sync=has_capability(caps, "frameworks:sync"))


@router.post("/custom", response_model=CatalogOut, status_code=201)
def add_custom(body: CustomFrameworkIn, db: Session = Depends(get_db), user=Depends(get_current_user)):
    """Make your own framework. Its items come from a CSV upload after this."""
    _can_sync(user)
    key = body.key.strip().lower()
    problem = custom.key_problem(key)
    if problem:
        raise HTTPException(status_code=422, detail=problem)
    name = body.name.strip()
    if not name or len(name) > 120:
        raise HTTPException(status_code=422, detail="Give it a name (up to 120 characters).")
    if db.query(Framework).filter(Framework.key == key).first() is not None:
        raise HTTPException(status_code=409, detail=f"A framework with the key {key} already exists.")
    description = (body.description or "").strip()[:1000] or None
    framework = Framework(key=key, name=name, type="custom", description=description,
                          metadata_json={"csv_catalog": True})
    db.add(framework)
    db.commit()
    db.refresh(framework)
    return _catalog_out(db, framework, {})


@router.delete("/custom/{key}", status_code=204)
def delete_custom(key: str, db: Session = Depends(get_db), user=Depends(get_current_user)):
    """Remove your own framework and its items. Packs that map to it keep
    their IDs; they just show as unknown until a framework with that key
    is loaded again."""
    _can_sync(user)
    framework = catalog_sync.get_framework(db, key)
    if key in SOURCES:
        raise HTTPException(status_code=422, detail="MITRE catalogs can't be removed.")
    if db.query(ExperienceFramework).filter(ExperienceFramework.framework_id == framework.id).first():
        raise HTTPException(status_code=409, detail="Experiences use this framework. Remove it from them first.")
    db.delete(framework)
    db.commit()


@router.post("/catalogs/{key}/check", response_model=SyncOut)
def check_online(key: str, db: Session = Depends(get_db), user=Depends(get_current_user)):
    """Fetch the newest release from MITRE and show what would change."""
    _can_sync(user)
    sync = catalog_sync.check(db, key, user.id)
    return _sync_out(db, sync, key)


@router.post("/catalogs/{key}/upload", response_model=SyncOut)
async def check_upload(
    key: str,
    files: list[UploadFile] = File(...),
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    """Offline: the same check, from files the admin downloaded elsewhere."""
    _can_sync(user)
    if not files or len(files) > MAX_UPLOAD_FILES:
        raise HTTPException(status_code=422, detail=f"Upload 1 to {MAX_UPLOAD_FILES} files.")
    raw: dict[str, bytes] = {}
    for upload in files:
        data = await upload.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            raise HTTPException(status_code=413, detail=f"{upload.filename} is too big.")
        name = (upload.filename or "upload").rsplit("/", 1)[-1].rsplit("\\", 1)[-1]
        raw[name] = data
    try:
        raw = unzip_all(raw)
    except CatalogError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    sync = catalog_sync.check(db, key, user.id, files=raw)
    return _sync_out(db, sync, key)


@router.post("/syncs/{sync_id}/apply", response_model=SyncOut)
def apply_check(sync_id: UUID, db: Session = Depends(get_db), user=Depends(get_current_user)):
    _can_sync(user)
    sync = catalog_sync.apply(db, sync_id)
    return _sync_out(db, sync)


@router.get("/syncs", response_model=list[SyncOut])
def list_syncs(
    key: str | None = None,
    limit: int = Query(30, ge=1, le=200),
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    _can_read(user)
    query = db.query(FrameworkSync, Framework.key).join(Framework, Framework.id == FrameworkSync.framework_id)
    if key:
        query = query.filter(Framework.key == key)
    rows = query.order_by(FrameworkSync.created_at.desc()).limit(limit).all()
    return [_sync_out(db, sync, framework_key) for sync, framework_key in rows]


@router.get("/catalogs/{key}/items", response_model=ItemPageOut)
def list_items(
    key: str,
    q: str | None = None,
    kind: str | None = None,
    include_retired: bool = False,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    _can_read(user)
    framework = catalog_sync.get_framework(db, key)
    query = db.query(FrameworkItem).filter(FrameworkItem.framework_id == framework.id)
    if kind:
        query = query.filter(FrameworkItem.kind == kind)
    if not include_retired:
        query = query.filter(FrameworkItem.deprecated.is_(False), FrameworkItem.revoked.is_(False),
                             FrameworkItem.in_latest.is_(True))
    if q and q.strip():
        like = f"%{q.strip()}%"
        query = query.filter(or_(FrameworkItem.external_id.ilike(like), FrameworkItem.name.ilike(like)))
    total = query.count()
    items = query.order_by(FrameworkItem.external_id.asc()).offset(offset).limit(limit).all()
    return ItemPageOut(items=[_item_out(key, i) for i in items], total=total)


def _names(db: Session, refs: set[str]) -> dict[str, str]:
    """ref -> item name, for refs into any loaded catalog."""
    by_key: dict[str, set[str]] = {}
    for ref in refs:
        if ":" in ref:
            key, ext = ref.split(":", 1)
            by_key.setdefault(key, set()).add(ext)
    names: dict[str, str] = {}
    for key, ids in by_key.items():
        rows = db.execute(
            select(FrameworkItem.external_id, FrameworkItem.name)
            .join(Framework, Framework.id == FrameworkItem.framework_id)
            .where(Framework.key == key, FrameworkItem.external_id.in_(list(ids)))
        ).all()
        for ext, name in rows:
            names[f"{key}:{ext}"] = name
    return names


@router.get("/catalogs/{key}/items/{external_id}", response_model=ItemDetailOut)
def get_item(key: str, external_id: str, db: Session = Depends(get_db), user=Depends(get_current_user)):
    _can_read(user)
    framework = catalog_sync.get_framework(db, key)
    item = (
        db.query(FrameworkItem)
        .filter(FrameworkItem.framework_id == framework.id, FrameworkItem.external_id == external_id)
        .one_or_none()
    )
    if item is None:
        raise HTTPException(status_code=404, detail=f"{key}:{external_id} is not loaded")
    ref = f"{key}:{external_id}"
    links_out = (
        db.query(FrameworkLink)
        .filter(FrameworkLink.framework_id == framework.id, FrameworkLink.from_external_id == external_id)
        .order_by(FrameworkLink.kind, FrameworkLink.to_ref).limit(MAX_LINKS + 1).all()
    )
    links_in = (
        db.query(FrameworkLink, Framework.key)
        .join(Framework, Framework.id == FrameworkLink.framework_id)
        .filter(FrameworkLink.to_ref == ref)
        .order_by(FrameworkLink.kind, Framework.key, FrameworkLink.from_external_id).limit(MAX_LINKS + 1).all()
    )
    truncated = len(links_out) > MAX_LINKS or len(links_in) > MAX_LINKS
    links_out, links_in = links_out[:MAX_LINKS], links_in[:MAX_LINKS]
    names = _names(db, {l.to_ref for l in links_out} | {f"{k}:{l.from_external_id}" for l, k in links_in})
    base = _item_out(key, item)
    return ItemDetailOut(
        **base.model_dump(),
        description=item.description, extra=item.extra or {},
        first_version=item.first_version, last_version=item.last_version,
        links_out=[LinkOut(kind=l.kind, ref=l.to_ref, name=names.get(l.to_ref), note=l.note) for l in links_out],
        links_in=[
            LinkOut(kind=l.kind, ref=f"{k}:{l.from_external_id}", name=names.get(f"{k}:{l.from_external_id}"),
                    note=l.note)
            for l, k in links_in
        ],
        links_truncated=truncated,
    )


@router.get("/lookup", response_model=LookupOut)
def lookup(refs: str = Query(..., description="Comma-separated, like attack:T1046,cwe:CWE-79"),
           db: Session = Depends(get_db), user=Depends(get_current_user)):
    """Which of these framework IDs are loaded (for checking content)."""
    _can_read(user)
    wanted = [r.strip() for r in refs.split(",") if r.strip()][:500]
    found: list[ItemOut] = []
    seen: set[str] = set()
    by_key: dict[str, list[str]] = {}
    for ref in wanted:
        if ":" in ref:
            key, ext = ref.split(":", 1)
            by_key.setdefault(key, []).append(ext)
    for key, ids in by_key.items():
        rows = (
            db.query(FrameworkItem)
            .join(Framework, Framework.id == FrameworkItem.framework_id)
            .filter(Framework.key == key, FrameworkItem.external_id.in_(ids))
            .all()
        )
        for item in rows:
            found.append(_item_out(key, item))
            seen.add(f"{key}:{item.external_id}")
    return LookupOut(found=found, unknown=[r for r in wanted if r not in seen])
