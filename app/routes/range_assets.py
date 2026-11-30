# app/routes/range_assets.py
#
# The range asset inventory: the devices the range is built from and how to
# reach them. Platform admin only; no org owns the range.
#
# Descriptive records only. Nothing here logs in to, changes or probes a
# device, and there is no password field anywhere (see migration 015).

import re
from datetime import datetime, timezone
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.policies import assert_platform_admin
from app.core.security import get_current_user
from app.db import get_db
from app.models.range_asset import RangeAsset
from app.schemas.range_asset import (
    ZONE_ORDER,
    AssetKind,
    AssetStatus,
    AssetZone,
    ImportRowError,
    RangeAssetCreate,
    RangeAssetImportIn,
    RangeAssetImportOut,
    RangeAssetOut,
    RangeAssetUpdate,
)
from app.services.range_assets_csv import COLUMNS, parse_csv, to_csv

router = APIRouter(prefix="/api/range/assets", tags=["Range"])


def _platform_admin(user=Depends(get_current_user)):
    assert_platform_admin(user)
    return user


def _natural_key(name: str) -> list:
    """Sort fp-9 before fp-10."""
    return [int(p) if p.isdigit() else p.lower() for p in re.split(r"(\d+)", name)]


def _sort_key(asset: RangeAsset) -> tuple:
    zone = ZONE_ORDER.index(asset.zone) if asset.zone in ZONE_ORDER else 99
    return (zone, _natural_key(asset.name))


def _get_or_404(db: Session, asset_id: UUID) -> RangeAsset:
    asset = db.get(RangeAsset, asset_id)
    if asset is None:
        raise HTTPException(status_code=404, detail="Asset not found")
    return asset


def _column_values(data: dict) -> dict:
    """Pydantic output -> column values (addresses as plain dicts)."""
    out = dict(data)
    if "addresses" in out and out["addresses"] is not None:
        out["addresses"] = [
            {k: v for k, v in a.items() if v is not None} for a in out["addresses"]
        ]
    return out


def _flush_or_409(db: Session, name: Optional[str]) -> None:
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409, detail=f"An asset named {name!r} already exists"
        )


@router.get("", response_model=list[RangeAssetOut])
def list_assets(
    zone: Optional[AssetZone] = None,
    kind: Optional[AssetKind] = None,
    status: Optional[AssetStatus] = None,
    q: Optional[str] = Query(default=None, max_length=100),
    db: Session = Depends(get_db),
    _user=Depends(_platform_admin),
):
    query = db.query(RangeAsset)
    if zone:
        query = query.filter(RangeAsset.zone == zone)
    if kind:
        query = query.filter(RangeAsset.kind == kind)
    if status:
        query = query.filter(RangeAsset.status == status)
    assets = query.all()
    if q:
        needle = q.lower()
        assets = [a for a in assets if needle in _search_text(a)]
    return sorted(assets, key=_sort_key)


def _search_text(a: RangeAsset) -> str:
    parts = [
        a.name, a.role, a.platform, a.host, a.ssh_alias, a.notes,
        str(a.mgmt_address or ""), str(a.seat_network or ""),
    ]
    parts += [f"{x.get('address', '')} {x.get('label') or ''}" for x in a.addresses or []]
    return " ".join(p for p in parts if p).lower()


@router.get("/export.csv")
def export_csv(db: Session = Depends(get_db), _user=Depends(_platform_admin)):
    assets = sorted(db.query(RangeAsset).all(), key=_sort_key)
    rows = [RangeAssetOut.model_validate(a).model_dump() for a in assets]
    return Response(
        content=to_csv(rows),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="range-assets.csv"'},
    )


@router.post("/import", response_model=RangeAssetImportOut)
def import_csv(
    body: RangeAssetImportIn,
    db: Session = Depends(get_db),
    _user=Depends(_platform_admin),
):
    """Add or update assets by name from a CSV. Assets not in the file are
    left alone. With apply=false (the default) nothing is saved. If any row
    has an error, nothing is saved even with apply=true."""
    rows, file_error = parse_csv(body.csv)
    if file_error:
        raise HTTPException(status_code=422, detail=file_error)
    if not rows:
        raise HTTPException(status_code=422, detail="the file has no assets in it")

    errors = [
        ImportRowError(line=r.line, name=r.name, message=r.error)
        for r in rows
        if r.error
    ]
    existing = {a.name: a for a in db.query(RangeAsset).all()}
    created: list[str] = []
    updated: list[str] = []
    unchanged: list[str] = []
    changes: list[tuple[Optional[RangeAsset], dict]] = []

    for r in rows:
        if r.asset is None:
            continue
        values = _column_values(r.asset.model_dump())
        current = existing.get(r.asset.name)
        if current is None:
            created.append(r.asset.name)
            changes.append((None, values))
            continue
        before = _column_values(
            RangeAssetOut.model_validate(current).model_dump(include=set(COLUMNS))
        )
        if before == values:
            unchanged.append(r.asset.name)
        else:
            updated.append(r.asset.name)
            changes.append((current, values))

    apply = body.apply and not errors
    if apply:
        now = datetime.now(timezone.utc)
        for current, values in changes:
            if current is None:
                db.add(RangeAsset(**values))
            else:
                for k, v in values.items():
                    setattr(current, k, v)
                current.updated_at = now
        db.commit()

    return RangeAssetImportOut(
        applied=apply,
        created=created,
        updated=updated,
        unchanged=unchanged,
        errors=errors,
    )


@router.post("", response_model=RangeAssetOut, status_code=201)
def create_asset(
    body: RangeAssetCreate,
    db: Session = Depends(get_db),
    _user=Depends(_platform_admin),
):
    asset = RangeAsset(**_column_values(body.model_dump()))
    db.add(asset)
    _flush_or_409(db, body.name)
    db.commit()
    db.refresh(asset)
    return asset


@router.get("/{asset_id}", response_model=RangeAssetOut)
def get_asset(
    asset_id: UUID, db: Session = Depends(get_db), _user=Depends(_platform_admin)
):
    return _get_or_404(db, asset_id)


@router.put("/{asset_id}", response_model=RangeAssetOut)
def update_asset(
    asset_id: UUID,
    body: RangeAssetUpdate,
    db: Session = Depends(get_db),
    _user=Depends(_platform_admin),
):
    asset = _get_or_404(db, asset_id)
    changes = _column_values(body.model_dump(exclude_unset=True))
    for required in ("name", "kind", "zone", "status", "role", "notes", "addresses"):
        if required in changes and changes[required] is None:
            raise HTTPException(status_code=422, detail=f"{required} cannot be empty")
    for k, v in changes.items():
        setattr(asset, k, v)
    asset.updated_at = datetime.now(timezone.utc)
    _flush_or_409(db, changes.get("name"))
    db.commit()
    db.refresh(asset)
    return asset


@router.delete("/{asset_id}", status_code=204)
def delete_asset(
    asset_id: UUID, db: Session = Depends(get_db), _user=Depends(_platform_admin)
):
    asset = _get_or_404(db, asset_id)
    db.delete(asset)
    db.commit()
    return Response(status_code=204)
