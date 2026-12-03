"""MITRE Engage: goals, approaches and activities, with the ATT&CK
techniques each activity can be used against (and the adversary
vulnerability it plays on, kept as the link's note)."""

from __future__ import annotations

import hashlib
import json

from .catalog import Catalog, CatalogError, Item, clean_text
from .fetch import http_get

BASE = "https://raw.githubusercontent.com/mitre/engage/main/Data/json/"
FILES = ("goals.json", "approaches.json", "activities.json", "attack_mapping.json")
SITE = "https://engage.mitre.org/matrix/detail"
KINDS = {"EGO": "goal", "SGO": "goal", "EAP": "approach", "SAP": "approach", "EAC": "activity", "SAC": "activity"}


def fetch() -> dict[str, bytes]:
    return {name: http_get(BASE + name) for name in FILES}


def parse(files: dict[str, bytes]) -> Catalog:
    missing = [name for name in FILES if name not in files]
    if missing:
        raise CatalogError("Engage needs " + ", ".join(FILES) + ". Missing: " + ", ".join(missing) + ".")
    docs = {}
    for name in FILES:
        try:
            docs[name] = json.loads(files[name])
        except ValueError as error:
            raise CatalogError(f"{name} is not valid JSON.") from error
    digest = hashlib.sha256(b"".join(files[name] for name in FILES)).hexdigest()[:8]
    catalog = Catalog(key="engage", version="data " + digest)

    for name in FILES[:3]:
        for obj in docs[name]:
            ext_id = obj.get("id", "")
            kind = KINDS.get(ext_id[:3])
            if not kind:
                continue
            page = {"goal": "goals", "approach": "approaches", "activity": "activities"}[kind]
            catalog.add(
                Item(
                    external_id=ext_id,
                    kind=kind,
                    name=obj.get("name", ext_id),
                    description=clean_text(obj.get("long_description") or obj.get("description")),
                    url=f"{SITE}/{page}/{ext_id}",
                    extra={"short": clean_text(obj.get("description"))} if obj.get("long_description") else {},
                )
            )
    for row in docs["attack_mapping.json"]:
        activity, technique = row.get("eac_id"), row.get("attack_id")
        if activity and technique and activity in catalog.items:
            catalog.link(activity, "engages", f"attack:{technique}", clean_text(row.get("eav"), 2000))
    return catalog
