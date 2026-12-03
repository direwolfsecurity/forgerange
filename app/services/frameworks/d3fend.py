"""MITRE D3FEND defensive techniques, from the ontology's JSON-LD file.

Every node with a d3fend-id (D3-NTA ...) is loaded. Tactics (Model,
Harden, Detect, Isolate, Deceive, Evict, Restore) are the classes under
DefensiveTactic; a technique's tactic comes from 'enables' on it or on
the technique above it.
"""

from __future__ import annotations

import hashlib
import json

from .catalog import Catalog, CatalogError, Item, clean_text
from .fetch import http_get

URL = "https://d3fend.mitre.org/ontologies/d3fend.json"
SITE = "https://d3fend.mitre.org"


def fetch() -> dict[str, bytes]:
    return {"d3fend.json": http_get(URL)}


def _values(value) -> list:
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


def _text(value) -> str:
    for one in _values(value):
        if isinstance(one, dict):
            one = one.get("@value")
        if isinstance(one, str) and one.strip():
            return one.strip()
    return ""


def _ids(value) -> list[str]:
    out = []
    for one in _values(value):
        if isinstance(one, dict) and isinstance(one.get("@id"), str):
            out.append(one["@id"])
        elif isinstance(one, str):
            out.append(one)
    return out


def _graph(files: dict[str, bytes]) -> tuple[list[dict], bytes]:
    for name, data in files.items():
        if not name.lower().endswith((".json", ".jsonld")):
            continue
        try:
            doc = json.loads(data)
        except ValueError as error:
            raise CatalogError(f"{name} is not valid JSON.") from error
        graph = doc.get("@graph") if isinstance(doc, dict) else doc if isinstance(doc, list) else None
        if isinstance(graph, list) and any(isinstance(n, dict) and "d3f:d3fend-id" in n for n in graph):
            return graph, data
    raise CatalogError("No D3FEND ontology found (d3fend.json).")


def parse(files: dict[str, bytes]) -> Catalog:
    graph, raw = _graph(files)
    nodes = {n["@id"]: n for n in graph if isinstance(n, dict) and isinstance(n.get("@id"), str)}

    version = ""
    for node in nodes.values():
        if "owl:Ontology" in _ids(node.get("@type")):
            version = _text(node.get("owl:versionInfo")) or _text(node.get("owl:versionIRI"))
    catalog = Catalog(key="d3fend", version=version or "data " + hashlib.sha256(raw).hexdigest()[:8])

    def parents(node: dict) -> list[str]:
        return [p for p in _ids(node.get("rdfs:subClassOf")) if p in nodes]

    tactic_nodes = {i for i, n in nodes.items() if "d3f:DefensiveTactic" in _ids(n.get("rdfs:subClassOf"))}

    def tactic_of(node_id: str, seen: set[str]) -> str | None:
        if node_id in seen:
            return None
        seen.add(node_id)
        node = nodes[node_id]
        for target in _ids(node.get("d3f:enables")):
            if target in tactic_nodes:
                return _text(nodes[target].get("rdfs:label")) or target.split(":")[-1]
        for parent in parents(node):
            found = tactic_of(parent, seen)
            if found:
                return found
        return None

    for node_id, node in nodes.items():
        ext_id = _text(node.get("d3f:d3fend-id"))
        if not ext_id.startswith("D3"):
            continue
        is_tactic = node_id in tactic_nodes
        parent_ids = [_text(nodes[p].get("d3f:d3fend-id")) for p in parents(node)]
        parent = next((p for p in parent_ids if p), None)
        extra = {}
        tactic = None if is_tactic else tactic_of(node_id, set())
        if tactic:
            extra["tactic"] = tactic
        kind_page = "tactic" if is_tactic else "technique"
        catalog.add(
            Item(
                external_id=ext_id,
                kind=kind_page,
                name=_text(node.get("rdfs:label")) or node_id.split(":")[-1],
                description=clean_text(_text(node.get("d3f:definition")) or _text(node.get("rdfs:comment"))),
                url=f"{SITE}/{kind_page}/{node_id}/",
                parent=None if is_tactic else parent,
                extra=extra,
            )
        )
        if parent and not is_tactic:
            catalog.link(ext_id, "child-of", f"d3fend:{parent}")
    return catalog
