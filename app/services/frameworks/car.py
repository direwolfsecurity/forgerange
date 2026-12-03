"""MITRE CAR (Cyber Analytics Repository), from the site's analytics.json.

CAR's data has no release number, so the version is a short hash of the
file: it changes only when the analytics change.
"""

from __future__ import annotations

import hashlib
import json

from .catalog import Catalog, CatalogError, Item
from .fetch import http_get

URL = "https://raw.githubusercontent.com/mitre-attack/car/master/docs/data/analytics.json"
SITE = "https://car.mitre.org/analytics"


def fetch() -> dict[str, bytes]:
    return {"analytics.json": http_get(URL)}


def parse(files: dict[str, bytes]) -> Catalog:
    for name, data in files.items():
        if not name.lower().endswith(".json"):
            continue
        try:
            doc = json.loads(data)
        except ValueError as error:
            raise CatalogError(f"{name} is not valid JSON.") from error
        if isinstance(doc, dict) and isinstance(doc.get("analytics"), list):
            break
    else:
        raise CatalogError("No CAR analytics found (analytics.json).")

    catalog = Catalog(key="car", version="data " + hashlib.sha256(data).hexdigest()[:8])
    for analytic in doc["analytics"]:
        ext_id = analytic.get("name", "")
        if not ext_id.startswith("CAR-"):
            continue
        tactics = sorted({t for a in analytic.get("attack") or [] for t in a.get("tactics") or []})
        catalog.add(
            Item(
                external_id=ext_id,
                kind="analytic",
                name=analytic.get("shortName") or ext_id,
                url=f"{SITE}/{ext_id}/",
                extra={"fields": analytic.get("fields") or [], "tactics": tactics},
            )
        )
        for mapping in analytic.get("attack") or []:
            technique = str(mapping.get("technique", "")).split("/")[-1]
            if technique.startswith("T"):
                catalog.link(ext_id, "detects", f"attack:{technique}", mapping.get("coverage") or "")
            for sub in mapping.get("subtechniques") or []:
                sub_id = str(sub).split("/")[-1]
                if sub_id.startswith("T"):
                    catalog.link(ext_id, "detects", f"attack:{sub_id}", mapping.get("coverage") or "")
    return catalog
