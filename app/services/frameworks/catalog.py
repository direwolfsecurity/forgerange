"""Plain data for a parsed catalog. No database here."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import asdict, dataclass, field

CITATION = re.compile(r"\s*\(Citation:[^)]*\)")
TAG = re.compile(r"</?(code|b|i|em|strong|p|br|xhtml:[a-z]+)\s*/?>", re.IGNORECASE)


def clean_text(text: str | None, limit: int = 20000) -> str:
    """Drop ATT&CK citation markers and simple HTML tags, trim spaces."""
    if not text:
        return ""
    text = CITATION.sub("", text)
    text = TAG.sub("", text)
    text = text.strip()
    if len(text) > limit:
        text = text[: limit - 1] + "…"
    return text


@dataclass
class Item:
    external_id: str
    kind: str
    name: str
    description: str = ""
    url: str | None = None
    parent: str | None = None
    platforms: list[str] = field(default_factory=list)
    domains: list[str] = field(default_factory=list)
    deprecated: bool = False
    revoked: bool = False
    extra: dict = field(default_factory=dict)

    @property
    def retired(self) -> bool:
        return self.deprecated or self.revoked

    def fingerprint(self) -> str:
        """Changes whenever anything we store about the item changes."""
        data = asdict(self)
        data["platforms"] = sorted(self.platforms)
        data["domains"] = sorted(self.domains)
        raw = json.dumps(data, sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]


@dataclass(frozen=True)
class Link:
    from_id: str
    kind: str
    to_ref: str
    note: str = ""


@dataclass
class Catalog:
    key: str
    version: str
    items: dict[str, Item] = field(default_factory=dict)
    links: dict[tuple[str, str, str], Link] = field(default_factory=dict)

    def add(self, item: Item) -> None:
        """Add an item. The same ID twice (ATT&CK domains share groups and
        data components): merge them. A current item beats a retired one."""
        old = self.items.get(item.external_id)
        if old is None:
            self.items[item.external_id] = item
            return
        if old.retired and not item.retired:
            item.domains = sorted(set(item.domains) | set(old.domains))
            item.platforms = sorted(set(item.platforms) | set(old.platforms))
            self.items[item.external_id] = item
            return
        if item.retired and not old.retired:
            return
        old.domains = sorted(set(old.domains) | set(item.domains))
        old.platforms = sorted(set(old.platforms) | set(item.platforms))

    def link(self, from_id: str, kind: str, to_ref: str, note: str = "") -> None:
        key = (from_id, kind, to_ref)
        if key not in self.links or (note and not self.links[key].note):
            self.links[key] = Link(from_id, kind, to_ref, note)

    def to_json(self) -> dict:
        return {
            "key": self.key,
            "version": self.version,
            "items": [asdict(i) for i in self.items.values()],
            "links": [asdict(l) for l in self.links.values()],
        }

    @classmethod
    def from_json(cls, data: dict) -> "Catalog":
        catalog = cls(key=data["key"], version=data["version"])
        for raw in data["items"]:
            item = Item(**raw)
            catalog.items[item.external_id] = item
        for raw in data["links"]:
            link = Link(**raw)
            catalog.links[(link.from_id, link.kind, link.to_ref)] = link
        return catalog


class CatalogError(ValueError):
    """The files could not be read as this catalog. Message is for people."""
