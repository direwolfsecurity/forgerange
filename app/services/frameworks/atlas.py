"""MITRE ATLAS (attacks on AI systems), from atlas-data's ATLAS.yaml."""

from __future__ import annotations

import yaml

from .catalog import Catalog, CatalogError, Item, clean_text
from .fetch import http_get

URL = "https://raw.githubusercontent.com/mitre-atlas/atlas-data/main/dist/ATLAS.yaml"
SITE = "https://atlas.mitre.org"
PAGES = {"tactic": "tactics", "technique": "techniques", "sub-technique": "techniques",
         "mitigation": "mitigations", "case-study": "studies"}


def fetch() -> dict[str, bytes]:
    return {"ATLAS.yaml": http_get(URL)}


def _attack_ref(obj: dict) -> str | None:
    ref = obj.get("ATT&CK-reference")
    if isinstance(ref, dict) and ref.get("id"):
        return ref["id"]
    return None


def parse(files: dict[str, bytes]) -> Catalog:
    doc = None
    for name, data in files.items():
        if name.lower().endswith((".yaml", ".yml")):
            try:
                doc = yaml.safe_load(data)
            except yaml.YAMLError as error:
                raise CatalogError(f"{name} is not valid YAML.") from error
            break
    if not isinstance(doc, dict) or not doc.get("matrices"):
        raise CatalogError("No ATLAS data found (ATLAS.yaml).")

    catalog = Catalog(key="atlas", version=str(doc.get("version") or "unknown"))

    def add(obj: dict, kind: str, parent: str | None = None, text_key: str = "description") -> str:
        ext_id = obj["id"]
        catalog.add(
            Item(
                external_id=ext_id,
                kind=kind,
                name=obj.get("name", ext_id),
                description=clean_text(obj.get(text_key)),
                url=f"{SITE}/{PAGES[kind]}/{ext_id}",
                parent=parent,
                extra={k: obj[k] for k in ("maturity", "category", "ml-lifecycle") if obj.get(k)},
            )
        )
        attack = _attack_ref(obj)
        if attack:
            catalog.link(ext_id, "maps-to", f"attack:{attack}")
        return ext_id

    for matrix in doc["matrices"]:
        for tactic in matrix.get("tactics") or []:
            add(tactic, "tactic")
        for technique in matrix.get("techniques") or []:
            parent = technique.get("subtechnique-of") or technique.get("specializes")
            ext_id = add(technique, "sub-technique" if parent else "technique", parent)
            if parent:
                catalog.link(ext_id, "subtechnique-of", f"atlas:{parent}")
            for tactic in technique.get("tactics") or []:
                catalog.link(ext_id, "in-tactic", f"atlas:{tactic}")
        for mitigation in matrix.get("mitigations") or []:
            ext_id = add(mitigation, "mitigation")
            for use in mitigation.get("techniques") or []:
                if isinstance(use, dict) and use.get("id"):
                    catalog.link(ext_id, "mitigates", f"atlas:{use['id']}", clean_text(use.get("use"), 4000))
    for study in doc.get("case-studies") or []:
        ext_id = add(study, "case-study", text_key="summary")
        for step in study.get("procedure") or []:
            if isinstance(step, dict) and step.get("technique"):
                catalog.link(ext_id, "uses", f"atlas:{step['technique']}", clean_text(step.get("description"), 4000))
    return catalog
