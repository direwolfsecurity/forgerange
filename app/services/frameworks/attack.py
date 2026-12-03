"""MITRE ATT&CK: Enterprise, Mobile and ICS, from the official STIX bundles.

Loads tactics, techniques and sub-techniques (red), mitigations (blue),
detection strategies, analytics, data components and data sources
(detections), groups, software and campaigns, and the links between them.
"Procedure examples" are the 'uses' links from a group, software or
campaign to a technique; their text is kept as the link's note.
"""

from __future__ import annotations

import json

from .catalog import Catalog, CatalogError, Item, clean_text
from .fetch import http_get

INDEX_URL = "https://raw.githubusercontent.com/mitre-attack/attack-stix-data/master/index.json"
DOMAINS = ("enterprise-attack", "mobile-attack", "ics-attack")
KILL_CHAINS = {
    "mitre-attack": "enterprise-attack",
    "mitre-mobile-attack": "mobile-attack",
    "mitre-ics-attack": "ics-attack",
}

KINDS = {
    "x-mitre-tactic": "tactic",
    "course-of-action": "mitigation",
    "x-mitre-detection-strategy": "detection",
    "x-mitre-analytic": "analytic",
    "x-mitre-data-component": "data-component",
    "x-mitre-data-source": "data-source",
    "intrusion-set": "group",
    "malware": "software",
    "tool": "software",
    "campaign": "campaign",
    "x-mitre-asset": "asset",
}

# relationship_type -> the link kind we store
RELATIONSHIPS = {
    "subtechnique-of": "subtechnique-of",
    "mitigates": "mitigates",
    "detects": "detects",
    "uses": "uses",
    "attributed-to": "attributed-to",
    "targets": "targets",
}


def _version_key(text: str) -> tuple[int, ...]:
    return tuple(int(part) for part in text.split(".") if part.isdigit())


def fetch() -> dict[str, bytes]:
    """The newest bundle of each domain, as listed in MITRE's index.json."""
    index = json.loads(http_get(INDEX_URL))
    files: dict[str, bytes] = {}
    for collection in index.get("collections", []):
        versions = collection.get("versions") or []
        if not versions:
            continue
        newest = max(versions, key=lambda v: _version_key(v.get("version", "0")))
        url = newest["url"]
        files[url.rsplit("/", 1)[-1]] = http_get(url)
    return files


def _external_id(obj: dict) -> tuple[str | None, str | None]:
    for ref in obj.get("external_references") or []:
        if ref.get("source_name") == "mitre-attack" and ref.get("external_id"):
            return ref["external_id"], ref.get("url")
    return None, None


def _bundle_domain(bundle: dict) -> str | None:
    for obj in bundle.get("objects", []):
        if obj.get("type") == "x-mitre-collection":
            for domain in DOMAINS:
                if domain.split("-")[0] in obj.get("name", "").lower():
                    return domain
    for obj in bundle.get("objects", []):
        for domain in obj.get("x_mitre_domains") or []:
            if domain in DOMAINS:
                return domain
    return None


def _bundle_version(bundle: dict) -> str:
    for obj in bundle.get("objects", []):
        if obj.get("type") == "x-mitre-collection":
            return str(obj.get("x_mitre_version") or "")
    return ""


def read_bundles(files: dict[str, bytes]) -> dict[str, dict]:
    """Find the three domain bundles among the files. All three are needed,
    so nothing goes missing by accident."""
    bundles: dict[str, dict] = {}
    for name, data in files.items():
        if not name.lower().endswith(".json"):
            continue
        try:
            bundle = json.loads(data)
        except ValueError as error:
            raise CatalogError(f"{name} is not valid JSON.") from error
        if not isinstance(bundle, dict) or bundle.get("type") != "bundle":
            continue
        domain = _bundle_domain(bundle)
        if domain:
            bundles[domain] = bundle
    missing = [d for d in DOMAINS if d not in bundles]
    if missing:
        raise CatalogError(
            "ATT&CK needs all three STIX bundles (enterprise, mobile, ics). Missing: " + ", ".join(missing) + "."
        )
    return bundles


def _technique_kind(obj: dict) -> str:
    return "sub-technique" if obj.get("x_mitre_is_subtechnique") else "technique"


def parse(files: dict[str, bytes]) -> Catalog:
    bundles = read_bundles(files)
    versions = sorted({_bundle_version(b) for b in bundles.values()} - {""})
    catalog = Catalog(key="attack", version=" / ".join(versions) or "unknown")

    stix_to_id: dict[str, str] = {}
    retired_stix: set[str] = set()
    tactic_ids: dict[tuple[str, str], str] = {}  # (domain, shortname) -> TA id
    techniques: list[tuple[str, dict, str]] = []
    analytics_of: list[tuple[str, list[str]]] = []
    log_sources: list[tuple[str, list]] = []
    component_parent: list[tuple[str, str]] = []

    for domain, bundle in bundles.items():
        for obj in bundle.get("objects", []):
            kind = "technique" if obj.get("type") == "attack-pattern" else KINDS.get(obj.get("type", ""))
            if kind is None:
                continue
            ext_id, url = _external_id(obj)
            if not ext_id:
                continue
            if kind == "technique":
                kind = _technique_kind(obj)
            deprecated = bool(obj.get("x_mitre_deprecated"))
            revoked = bool(obj.get("revoked"))
            if deprecated or revoked:
                retired_stix.add(obj["id"])
            # Old mitigations reused technique IDs (T1174 ...). Skip those.
            if kind == "mitigation" and not ext_id.startswith("M"):
                continue
            stix_to_id[obj["id"]] = ext_id
            extra: dict = {}
            if obj.get("type") in ("malware", "tool"):
                extra["software_type"] = obj["type"]
            if obj.get("aliases") or obj.get("x_mitre_aliases"):
                extra["aliases"] = [a for a in (obj.get("aliases") or obj.get("x_mitre_aliases")) if a != obj.get("name")]
            if kind == "tactic" and obj.get("x_mitre_shortname"):
                extra["shortname"] = obj["x_mitre_shortname"]
                tactic_ids[(domain, obj["x_mitre_shortname"])] = ext_id
            if kind in ("technique", "sub-technique"):
                techniques.append((ext_id, obj, domain))
            if kind == "detection":
                analytics_of.append((ext_id, obj.get("x_mitre_analytic_refs") or []))
            if kind == "analytic":
                log_sources.append((ext_id, obj.get("x_mitre_log_source_references") or []))
            if kind == "data-component" and obj.get("x_mitre_data_source_ref"):
                component_parent.append((ext_id, obj["x_mitre_data_source_ref"]))
            parent = ext_id.split(".")[0] if kind == "sub-technique" and "." in ext_id else None
            catalog.add(
                Item(
                    external_id=ext_id,
                    kind=kind,
                    name=obj.get("name", ext_id),
                    description=clean_text(obj.get("description")),
                    url=url,
                    parent=parent,
                    platforms=sorted(obj.get("x_mitre_platforms") or []),
                    domains=[domain],
                    deprecated=deprecated,
                    revoked=revoked,
                    extra=extra,
                )
            )

    # Technique -> tactic, from its kill chain phases.
    for ext_id, obj, domain in techniques:
        for phase in obj.get("kill_chain_phases") or []:
            phase_domain = KILL_CHAINS.get(phase.get("kill_chain_name"), domain)
            tactic = tactic_ids.get((phase_domain, phase.get("phase_name")))
            if tactic:
                catalog.link(ext_id, "in-tactic", f"attack:{tactic}")

    for det_id, refs in analytics_of:
        for ref in refs:
            if ref in stix_to_id:
                catalog.link(det_id, "has-analytic", f"attack:{stix_to_id[ref]}")
    for an_id, refs in log_sources:
        for ref in refs:
            component = stix_to_id.get(ref.get("x_mitre_data_component_ref", "")) if isinstance(ref, dict) else None
            if component:
                note = " ".join(str(ref.get(k, "")) for k in ("name", "channel")).strip()
                catalog.link(an_id, "uses-data-component", f"attack:{component}", note)
    for dc_id, source_ref in component_parent:
        if source_ref in stix_to_id:
            catalog.items[dc_id].parent = stix_to_id[source_ref]

    for bundle in bundles.values():
        for obj in bundle.get("objects", []):
            if obj.get("type") != "relationship":
                continue
            if obj.get("revoked") or obj.get("x_mitre_deprecated"):
                continue
            kind = RELATIONSHIPS.get(obj.get("relationship_type", ""))
            source, target = obj.get("source_ref"), obj.get("target_ref")
            if not kind or source in retired_stix or target in retired_stix:
                continue
            if source not in stix_to_id or target not in stix_to_id:
                continue
            note = clean_text(obj.get("description"), limit=4000)
            catalog.link(stix_to_id[source], kind, f"attack:{stix_to_id[target]}", note)

    return catalog
