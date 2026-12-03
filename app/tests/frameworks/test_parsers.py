"""Each catalog reader, on tiny made-up files in MITRE's formats."""

import json

import pytest

from app.services.frameworks import atlas, attack, capec, car, cwe, d3fend, engage
from app.services.frameworks.catalog import CatalogError
from app.services.frameworks.fetch import unzip_all

from .helpers import ATLAS_YAML, CAPEC, CAR, CWE_XML, D3FEND, ENGAGE, attack_files, zip_of


def links(catalog, from_id):
    return {(l.kind, l.to_ref) for l in catalog.links.values() if l.from_id == from_id}


def test_attack_reads_all_three_domains():
    catalog = attack.parse(attack_files())
    assert catalog.version == "1.0"
    t = catalog.items["T1046"]
    assert t.kind == "technique" and t.platforms == ["Linux"]
    assert t.description == "Find services."  # citation dropped
    assert catalog.items["T1046.001"].kind == "sub-technique"
    assert catalog.items["T1046.001"].parent == "T1046"
    assert catalog.items["M1031"].kind == "mitigation"
    assert catalog.items["DET0101"].kind == "detection"
    assert catalog.items["AN0101"].kind == "analytic"
    # Shared across domains: one item, all domains.
    assert catalog.items["G0001"].domains == ["enterprise-attack", "ics-attack", "mobile-attack"]
    assert catalog.items["T8046"].domains == ["ics-attack"]
    # Old mitigations that reused technique IDs are skipped.
    assert "T1174" not in catalog.items
    assert links(catalog, "T1046") >= {("in-tactic", "attack:TA0007")}
    assert ("in-tactic", "attack:TA0032") in links(catalog, "T6046")
    assert ("mitigates", "attack:T1046") in links(catalog, "M1031")
    assert ("detects", "attack:T1046") in links(catalog, "DET0101")
    assert ("has-analytic", "attack:AN0101") in links(catalog, "DET0101")
    assert ("uses-data-component", "attack:DC0078") in links(catalog, "AN0101")
    procedure = catalog.links[("G0001", "uses", "attack:T1046")]
    assert procedure.note == "The group scanned ports."


def test_attack_needs_all_domains():
    files = attack_files()
    files.pop("ics-attack-1.0.json")
    with pytest.raises(CatalogError, match="ics-attack"):
        attack.parse(files)


def test_attack_from_a_zip():
    files = unzip_all({"attack.zip": zip_of(attack_files())})
    assert "T1046" in attack.parse(files).items


def test_d3fend():
    catalog = d3fend.parse({"d3fend.json": json.dumps(D3FEND).encode()})
    assert catalog.version == "1.2.0"
    assert catalog.items["D3-NTA"].extra == {"tactic": "Detect"}
    caa = catalog.items["D3-CAA"]
    assert caa.name == "Connection Attempt Analysis"
    assert caa.parent == "D3-NTA" and caa.extra == {"tactic": "Detect"}
    assert caa.url == "https://d3fend.mitre.org/technique/d3f:ConnectionAttemptAnalysis/"
    assert catalog.items["D3-DTC"].kind == "tactic"
    assert len(catalog.items) == 3


def test_cwe():
    catalog = cwe.parse(unzip_all({"cwec_latest.xml.zip": zip_of({"cwec_v4.99.xml": CWE_XML})}))
    assert catalog.version == "4.99"
    xss = catalog.items["CWE-79"]
    assert xss.parent == "CWE-74"
    assert "input" in xss.description
    assert ("related-attack-pattern", "capec:CAPEC-63") in links(catalog, "CWE-79")
    assert catalog.items["CWE-1"].deprecated
    assert catalog.items["CWE-990"].kind == "category"
    assert catalog.items["CWE-1000"].kind == "view"


def test_atlas():
    catalog = atlas.parse({"ATLAS.yaml": ATLAS_YAML})
    assert catalog.version == "9.9.0"
    assert catalog.items["AML.T0000.001"].parent == "AML.T0000"
    assert ("maps-to", "attack:TA0043") in links(catalog, "AML.TA0002")
    assert ("mitigates", "atlas:AML.T0000") in links(catalog, "AML.M0000")
    assert ("uses", "atlas:AML.T0000.001") in links(catalog, "AML.CS0000")


def test_capec():
    catalog = capec.parse({"stix-capec.json": json.dumps(CAPEC).encode()})
    assert set(catalog.items) == {"CAPEC-300", "CAPEC-169"}
    assert catalog.items["CAPEC-300"].parent == "CAPEC-169"
    assert links(catalog, "CAPEC-300") == {
        ("child-of", "capec:CAPEC-169"), ("related-weakness", "cwe:CWE-200"), ("maps-to", "attack:T1046")}


def test_car_and_engage():
    catalog = car.parse({"analytics.json": json.dumps(CAR).encode()})
    assert list(catalog.items) == ["CAR-2021-01-001"]
    assert catalog.version.startswith("data ")
    assert ("detects", "attack:T1046") in links(catalog, "CAR-2021-01-001")

    files = {name: json.dumps(data).encode() for name, data in ENGAGE.items()}
    catalog = engage.parse(files)
    assert {i.kind for i in catalog.items.values()} == {"goal", "approach", "activity"}
    assert catalog.items["EAC0005"].description == "Bait, long."
    assert ("engages", "attack:T1046") in links(catalog, "EAC0005")


def test_wrong_file_is_a_clear_error():
    with pytest.raises(CatalogError):
        cwe.parse({"notes.txt": b"hello"})
    with pytest.raises(CatalogError):
        d3fend.parse({"d3fend.json": b"{not json"})
