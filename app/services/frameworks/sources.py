"""The catalogs ForgeRange knows how to load. Key = frameworks.key and the
prefix used in learning packs (attack:T1046)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from . import atlas, attack, capec, car, cwe, d3fend, engage
from .catalog import Catalog


@dataclass(frozen=True)
class Source:
    key: str
    fetch: Callable[[], dict[str, bytes]]
    parse: Callable[[dict[str, bytes]], Catalog]
    where: str  # where the files come from, shown to the admin
    upload_hint: str  # which files to upload when offline


SOURCES: dict[str, Source] = {
    "attack": Source("attack", attack.fetch, attack.parse, attack.INDEX_URL,
                     "enterprise-attack-*.json, mobile-attack-*.json and ics-attack-*.json (or one zip of them)"),
    "d3fend": Source("d3fend", d3fend.fetch, d3fend.parse, d3fend.URL, "d3fend.json"),
    "car": Source("car", car.fetch, car.parse, car.URL, "analytics.json from the CAR repo (docs/data)"),
    "engage": Source("engage", engage.fetch, engage.parse, engage.BASE,
                     "goals.json, approaches.json, activities.json, attack_mapping.json (or one zip)"),
    "atlas": Source("atlas", atlas.fetch, atlas.parse, atlas.URL, "ATLAS.yaml"),
    "capec": Source("capec", capec.fetch, capec.parse, capec.URL, "stix-capec.json"),
    "cwe": Source("cwe", cwe.fetch, cwe.parse, cwe.URL, "cwec_latest.xml.zip (or the cwec_*.xml inside it)"),
}
