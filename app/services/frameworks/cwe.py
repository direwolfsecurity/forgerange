"""MITRE CWE weaknesses, categories and views, from the CWE XML list
(cwec_latest.xml.zip). A weakness's parent is its primary ChildOf in the
Research view (1000)."""

from __future__ import annotations

import xml.etree.ElementTree as ET

from .catalog import Catalog, CatalogError, Item, clean_text
from .fetch import http_get, unzip_all

URL = "https://cwe.mitre.org/data/xml/cwec_latest.xml.zip"
RESEARCH_VIEW = "1000"


def fetch() -> dict[str, bytes]:
    return unzip_all({"cwec_latest.xml.zip": http_get(URL)})


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _child(element: ET.Element, name: str) -> ET.Element | None:
    for child in element:
        if _local(child.tag) == name:
            return child
    return None


def _children(element: ET.Element | None, name: str) -> list[ET.Element]:
    if element is None:
        return []
    return [child for child in element if _local(child.tag) == name]


def _text_of(element: ET.Element | None) -> str:
    if element is None:
        return ""
    return " ".join(" ".join(element.itertext()).split())


def _root(files: dict[str, bytes]) -> ET.Element:
    for name, data in unzip_all(files).items():
        if not name.lower().endswith(".xml"):
            continue
        try:
            root = ET.fromstring(data)
        except ET.ParseError as error:
            raise CatalogError(f"{name} is not valid XML.") from error
        if _local(root.tag) == "Weakness_Catalog":
            return root
    raise CatalogError("No CWE list found (cwec_*.xml or cwec_latest.xml.zip).")


def parse(files: dict[str, bytes]) -> Catalog:
    root = _root(files)
    catalog = Catalog(key="cwe", version=root.get("Version") or "unknown")

    for weakness in _children(_child(root, "Weaknesses"), "Weakness"):
        ext_id = f"CWE-{weakness.get('ID')}"
        parent = None
        related = _children(_child(weakness, "Related_Weaknesses"), "Related_Weakness")
        for rel in related:
            target = f"CWE-{rel.get('CWE_ID')}"
            nature = rel.get("Nature", "")
            if nature == "ChildOf" and rel.get("View_ID") == RESEARCH_VIEW:
                if parent is None or rel.get("Ordinal") == "Primary":
                    parent = target
            if nature:
                catalog.link(ext_id, nature.lower(), f"cwe:{target}")
        for pattern in _children(_child(weakness, "Related_Attack_Patterns"), "Related_Attack_Pattern"):
            catalog.link(ext_id, "related-attack-pattern", f"capec:CAPEC-{pattern.get('CAPEC_ID')}")
        status = weakness.get("Status", "")
        catalog.add(
            Item(
                external_id=ext_id,
                kind="weakness",
                name=weakness.get("Name", ext_id),
                description=clean_text(_text_of(_child(weakness, "Description"))),
                url=f"https://cwe.mitre.org/data/definitions/{weakness.get('ID')}.html",
                parent=parent,
                deprecated=status in ("Deprecated", "Obsolete"),
                extra={k.lower(): weakness.get(k) for k in ("Abstraction", "Structure", "Status") if weakness.get(k)},
            )
        )

    for category in _children(_child(root, "Categories"), "Category"):
        ext_id = f"CWE-{category.get('ID')}"
        for member in _children(_child(category, "Relationships"), "Has_Member"):
            catalog.link(ext_id, "has-member", f"cwe:CWE-{member.get('CWE_ID')}")
        catalog.add(
            Item(
                external_id=ext_id,
                kind="category",
                name=category.get("Name", ext_id),
                description=clean_text(_text_of(_child(category, "Summary"))),
                url=f"https://cwe.mitre.org/data/definitions/{category.get('ID')}.html",
                deprecated=category.get("Status") in ("Deprecated", "Obsolete"),
            )
        )

    for view in _children(_child(root, "Views"), "View"):
        ext_id = f"CWE-{view.get('ID')}"
        catalog.add(
            Item(
                external_id=ext_id,
                kind="view",
                name=view.get("Name", ext_id),
                description=clean_text(_text_of(_child(view, "Objective"))),
                url=f"https://cwe.mitre.org/data/definitions/{view.get('ID')}.html",
                deprecated=view.get("Status") in ("Deprecated", "Obsolete"),
                extra={"type": view.get("Type")} if view.get("Type") else {},
            )
        )
    return catalog
