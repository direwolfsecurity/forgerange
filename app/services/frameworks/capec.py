"""MITRE CAPEC attack patterns, from the STIX bundle in mitre/cti.

Links each pattern to its parent, to the CWE weaknesses it uses and to
the ATT&CK techniques it maps to.
"""

from __future__ import annotations

import json

from .catalog import Catalog, CatalogError, Item, clean_text
from .fetch import http_get

URL = "https://raw.githubusercontent.com/mitre/cti/master/capec/2.1/stix-capec.json"


def fetch() -> dict[str, bytes]:
    return {"stix-capec.json": http_get(URL)}


def _refs(obj: dict, source: str) -> list[dict]:
    return [r for r in obj.get("external_references") or [] if r.get("source_name") == source]


def parse(files: dict[str, bytes]) -> Catalog:
    bundle = None
    for name, data in files.items():
        if name.lower().endswith(".json"):
            try:
                doc = json.loads(data)
            except ValueError as error:
                raise CatalogError(f"{name} is not valid JSON.") from error
            if isinstance(doc, dict) and any(
                o.get("type") == "attack-pattern" and _refs(o, "capec") for o in doc.get("objects", [])
            ):
                bundle = doc
                break
    if bundle is None:
        raise CatalogError("No CAPEC STIX bundle found (stix-capec.json).")

    patterns = [o for o in bundle["objects"] if o.get("type") == "attack-pattern" and _refs(o, "capec")]
    versions = {str(o.get("x_capec_version")) for o in patterns if o.get("x_capec_version")}
    catalog = Catalog(key="capec", version=" / ".join(sorted(versions)) or "unknown")
    stix_to_id = {o["id"]: _refs(o, "capec")[0]["external_id"] for o in patterns}

    for obj in patterns:
        ref = _refs(obj, "capec")[0]
        ext_id = ref["external_id"]
        parents = [stix_to_id[p] for p in obj.get("x_capec_child_of_refs") or [] if p in stix_to_id]
        status = obj.get("x_capec_status", "")
        extra = {k: obj[f"x_capec_{k}"] for k in ("abstraction", "likelihood_of_attack", "typical_severity", "status")
                 if obj.get(f"x_capec_{k}")}
        catalog.add(
            Item(
                external_id=ext_id,
                kind="attack-pattern",
                name=obj.get("name", ext_id),
                description=clean_text(obj.get("description")),
                url=ref.get("url"),
                parent=parents[0] if parents else None,
                domains=sorted(obj.get("x_capec_domains") or []),
                deprecated=status == "Deprecated" or bool(obj.get("x_mitre_deprecated")),
                revoked=bool(obj.get("revoked")),
                extra=extra,
            )
        )
        for parent in parents:
            catalog.link(ext_id, "child-of", f"capec:{parent}")
        for cwe in _refs(obj, "cwe"):
            if cwe.get("external_id"):
                catalog.link(ext_id, "related-weakness", f"cwe:{cwe['external_id']}")
        for attack in _refs(obj, "ATTACK"):
            if attack.get("external_id"):
                technique = attack["external_id"]
                if not technique.startswith("T"):
                    technique = "T" + technique
                catalog.link(ext_id, "maps-to", f"attack:{technique}")
    return catalog
