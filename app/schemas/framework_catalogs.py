# app/schemas/framework_catalogs.py
#
# MITRE catalogs and the Sync button (migration 019).

from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class SyncOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    framework_key: str
    source: str
    source_detail: str
    version: Optional[str] = None
    status: str
    summary: dict
    error: Optional[str] = None
    created_at: datetime
    applied_at: Optional[datetime] = None
    by: Optional[str] = None


class CatalogOut(BaseModel):
    key: str
    name: str
    description: Optional[str] = None
    version: Optional[str] = None
    items: int
    kinds: dict[str, int]
    where: str
    upload_hint: str
    custom: bool = False
    last_applied_at: Optional[datetime] = None
    pending: Optional[SyncOut] = None
    last_failed: Optional[SyncOut] = None


class CustomFrameworkIn(BaseModel):
    key: str
    name: str
    description: Optional[str] = None


class CatalogListOut(BaseModel):
    catalogs: list[CatalogOut]
    can_sync: bool


class ItemOut(BaseModel):
    ref: str
    external_id: str
    kind: str
    name: str
    url: Optional[str] = None
    parent: Optional[str] = None
    platforms: list[str]
    domains: list[str]
    deprecated: bool
    revoked: bool
    in_latest: bool


class ItemPageOut(BaseModel):
    items: list[ItemOut]
    total: int


class LinkOut(BaseModel):
    kind: str
    ref: str
    name: Optional[str] = None
    note: str


class ItemDetailOut(ItemOut):
    description: str
    extra: dict
    first_version: Optional[str] = None
    last_version: Optional[str] = None
    links_out: list[LinkOut]
    links_in: list[LinkOut]
    links_truncated: bool


class LookupOut(BaseModel):
    found: list[ItemOut]
    unknown: list[str]
