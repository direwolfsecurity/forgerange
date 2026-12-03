"""Tiny made-up catalog files in each MITRE format, for the tests."""

import io
import json
import zipfile
from uuid import uuid4

from app.core.security import hash_password
from app.models import Organization, User
from app.models.enums import RoleType


def make_org(db):
    org = Organization(name=f"Org-{uuid4().hex[:8]}")
    db.add(org)
    db.flush()
    return org


def make_user(db, role=RoleType.admin, org=None):
    user = User(
        username=f"u{uuid4().hex[:10]}",
        password_hash=hash_password("pw-not-used-12"),
        role=role,
        platform_roles=[role.value],
        org_id=org.id if org else None,
    )
    db.add(user)
    db.flush()
    return user


def _ref(ext_id, kind="techniques"):
    return [{"source_name": "mitre-attack", "external_id": ext_id,
             "url": f"https://attack.mitre.org/{kind}/{ext_id}"}]


def attack_bundle(domain, version="1.0", extra_technique=True, technique_name="Network Service Discovery"):
    """A minimal STIX bundle for one ATT&CK domain."""
    short = domain.split("-")[0]
    chain = {"enterprise": "mitre-attack", "mobile": "mitre-mobile-attack", "ics": "mitre-ics-attack"}[short]
    prefix = {"enterprise": "1", "mobile": "6", "ics": "8"}[short]
    tactic_id = {"enterprise": "TA0007", "mobile": "TA0032", "ics": "TA0102"}[short]
    tech, sub = f"T{prefix}046", f"T{prefix}046.001"
    objects = [
        {"type": "x-mitre-collection", "id": f"x-mitre-collection--{short}",
         "name": f"{short.title()} ATT&CK", "x_mitre_version": version},
        {"type": "x-mitre-tactic", "id": f"x-mitre-tactic--{short}", "name": "Discovery",
         "x_mitre_shortname": "discovery", "external_references": _ref(tactic_id, "tactics"),
         "x_mitre_domains": [domain]},
        {"type": "attack-pattern", "id": f"attack-pattern--{short}-1", "name": technique_name,
         "description": "Find services. (Citation: Someone 2020)", "x_mitre_platforms": ["Linux"],
         "kill_chain_phases": [{"kill_chain_name": chain, "phase_name": "discovery"}],
         "external_references": _ref(tech), "x_mitre_domains": [domain]},
        {"type": "course-of-action", "id": f"course-of-action--{short}", "name": "Segment it",
         "external_references": _ref(f"M{prefix}031", "mitigations"), "x_mitre_domains": [domain]},
        {"type": "course-of-action", "id": f"course-of-action--{short}-old", "name": "Old style",
         "x_mitre_deprecated": True, "external_references": _ref("T1174", "mitigations")},
        {"type": "x-mitre-detection-strategy", "id": f"x-mitre-detection-strategy--{short}",
         "name": "Spot scans", "external_references": _ref(f"DET0{prefix}01", "detectionstrategies"),
         "x_mitre_analytic_refs": [f"x-mitre-analytic--{short}"]},
        {"type": "x-mitre-analytic", "id": f"x-mitre-analytic--{short}", "name": "Analytic 1",
         "external_references": _ref(f"AN0{prefix}01", "detectionstrategies"),
         "x_mitre_log_source_references": [
             {"x_mitre_data_component_ref": "x-mitre-data-component--shared", "name": "zeek", "channel": "conn"}]},
        {"type": "x-mitre-data-component", "id": "x-mitre-data-component--shared", "name": "Network Traffic Flow",
         "external_references": _ref("DC0078", "datacomponents"), "x_mitre_domains": [domain]},
        {"type": "intrusion-set", "id": "intrusion-set--shared", "name": "Example Group",
         "external_references": _ref("G0001", "groups"), "x_mitre_domains": [domain]},
        {"type": "relationship", "id": f"relationship--{short}-1", "relationship_type": "mitigates",
         "source_ref": f"course-of-action--{short}", "target_ref": f"attack-pattern--{short}-1",
         "description": "Split the network."},
        {"type": "relationship", "id": f"relationship--{short}-2", "relationship_type": "detects",
         "source_ref": f"x-mitre-detection-strategy--{short}", "target_ref": f"attack-pattern--{short}-1"},
        {"type": "relationship", "id": f"relationship--{short}-3", "relationship_type": "uses",
         "source_ref": "intrusion-set--shared", "target_ref": f"attack-pattern--{short}-1",
         "description": "The group scanned ports."},
    ]
    if extra_technique:
        objects += [
            {"type": "attack-pattern", "id": f"attack-pattern--{short}-2", "name": "Sub one",
             "x_mitre_is_subtechnique": True, "external_references": _ref(sub)},
            {"type": "relationship", "id": f"relationship--{short}-4", "relationship_type": "subtechnique-of",
             "source_ref": f"attack-pattern--{short}-2", "target_ref": f"attack-pattern--{short}-1"},
        ]
    return {"type": "bundle", "id": f"bundle--{short}", "objects": objects}


def attack_files(**kwargs) -> dict[str, bytes]:
    return {
        f"{d}-1.0.json": json.dumps(attack_bundle(d, **kwargs)).encode()
        for d in ("enterprise-attack", "mobile-attack", "ics-attack")
    }


def zip_of(files: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, data in files.items():
            archive.writestr(f"folder/{name}", data)
    return buffer.getvalue()


D3FEND = {
    "@context": {},
    "@graph": [
        {"@id": "d3f:", "@type": "owl:Ontology", "owl:versionInfo": "1.2.0"},
        {"@id": "d3f:Detect", "@type": "owl:Class", "rdfs:label": "Detect",
         "rdfs:subClassOf": {"@id": "d3f:DefensiveTactic"}, "d3f:d3fend-id": "D3-DTC"},
        {"@id": "d3f:DefensiveTactic", "@type": "owl:Class", "rdfs:label": "Defensive Tactic"},
        {"@id": "d3f:NetworkTrafficAnalysis", "@type": "owl:Class", "rdfs:label": "Network Traffic Analysis",
         "d3f:d3fend-id": "D3-NTA", "d3f:definition": "Analyzing network traffic.",
         "d3f:enables": {"@id": "d3f:Detect"}},
        {"@id": "d3f:ConnectionAttemptAnalysis", "@type": ["owl:Class", "owl:NamedIndividual"],
         "rdfs:label": [{"@value": "Connection Attempt Analysis"}], "d3f:d3fend-id": "D3-CAA",
         "d3f:definition": {"@value": "Looking at connection attempts."},
         "rdfs:subClassOf": [{"@id": "d3f:NetworkTrafficAnalysis"}, {"@id": "_:b1"}]},
        {"@id": "d3f:Thing", "rdfs:label": "No ID, not loaded"},
    ],
}

CWE_XML = b"""<?xml version="1.0" encoding="UTF-8"?>
<Weakness_Catalog Name="CWE" Version="4.99" xmlns="http://cwe.mitre.org/cwe-7"
  xmlns:xhtml="http://www.w3.org/1999/xhtml">
  <Weaknesses>
    <Weakness ID="74" Name="Injection" Abstraction="Class" Structure="Simple" Status="Incomplete">
      <Description>Bad input reaches a command.</Description>
    </Weakness>
    <Weakness ID="79" Name="Cross-site Scripting" Abstraction="Base" Structure="Simple" Status="Stable">
      <Description>The product does not neutralize <xhtml:b>input</xhtml:b> in a web page.</Description>
      <Related_Weaknesses>
        <Related_Weakness Nature="ChildOf" CWE_ID="74" View_ID="1000" Ordinal="Primary"/>
        <Related_Weakness Nature="ChildOf" CWE_ID="990" View_ID="699"/>
      </Related_Weaknesses>
      <Related_Attack_Patterns><Related_Attack_Pattern CAPEC_ID="63"/></Related_Attack_Patterns>
    </Weakness>
    <Weakness ID="1" Name="Old" Abstraction="Base" Structure="Simple" Status="Deprecated">
      <Description>Gone.</Description>
    </Weakness>
  </Weaknesses>
  <Categories>
    <Category ID="990" Name="Web problems" Status="Draft">
      <Summary>Web things.</Summary>
      <Relationships><Has_Member CWE_ID="79" View_ID="699"/></Relationships>
    </Category>
  </Categories>
  <Views>
    <View ID="1000" Name="Research Concepts" Type="Graph" Status="Draft"><Objective>All of it.</Objective></View>
  </Views>
</Weakness_Catalog>
"""

ATLAS_YAML = b"""
id: ATLAS
name: Adversarial Threat Landscape for AI Systems
version: 9.9.0
matrices:
- id: ATLAS
  name: ATLAS Matrix
  tactics:
  - id: AML.TA0002
    name: Reconnaissance
    description: Learn about the AI system.
    ATT&CK-reference: {id: TA0043, url: https://attack.mitre.org/tactics/TA0043/}
  techniques:
  - id: AML.T0000
    name: Search Open Technical Databases
    description: Read papers.
    tactics: [AML.TA0002]
  - id: AML.T0000.001
    name: Journals
    description: Read journals.
    subtechnique-of: AML.T0000
  mitigations:
  - id: AML.M0000
    name: Limit Public Release
    description: Say less.
    techniques:
    - {id: AML.T0000, use: Do not publish details.}
case-studies:
- id: AML.CS0000
  name: A study
  summary: Something happened.
  procedure:
  - {tactic: AML.TA0002, technique: AML.T0000.001, description: They read journals.}
"""

CAPEC = {
    "type": "bundle",
    "objects": [
        {"type": "attack-pattern", "id": "attack-pattern--1", "name": "Port Scanning", "x_capec_version": "3.9",
         "x_capec_status": "Stable", "x_capec_abstraction": "Standard",
         "x_capec_child_of_refs": ["attack-pattern--2"],
         "external_references": [
             {"source_name": "capec", "external_id": "CAPEC-300", "url": "https://capec.mitre.org/x"},
             {"source_name": "cwe", "external_id": "CWE-200"},
             {"source_name": "ATTACK", "external_id": "1046"}]},
        {"type": "attack-pattern", "id": "attack-pattern--2", "name": "Footprinting", "x_capec_version": "3.9",
         "external_references": [{"source_name": "capec", "external_id": "CAPEC-169"}]},
        {"type": "course-of-action", "id": "course-of-action--1", "name": "not loaded"},
    ],
}

CAR = {"analytics": [
    {"name": "CAR-2021-01-001", "shortName": "Identifying Port Scanning Activity", "fields": ["flow"],
     "attack": [{"technique": "Technique/T1046", "tactics": ["Discovery"], "coverage": "Moderate"}]},
    {"name": "not-a-car-id", "shortName": "skip me", "attack": []},
]}

ENGAGE = {
    "goals.json": [{"id": "EGO0001", "name": "Expose", "description": "Find them."}],
    "approaches.json": [{"id": "EAP0002", "name": "Detect", "description": "Watch."}],
    "activities.json": [{"id": "EAC0005", "name": "Lures", "description": "Bait.", "long_description": "Bait, long."}],
    "attack_mapping.json": [{"attack_id": "T1046", "eac_id": "EAC0005", "eav": "They look for services."}],
}
