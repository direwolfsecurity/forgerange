#/app/tests/anchors/test_anchors_schema_gaps.py
#
# Regression coverage for gaps closed alongside the anchors-authoring UI:
# - AnchorRuleAuthoringOut previously exposed only id+created_at, so the
#   nested rules[] on an anchor could never show what a rule actually
#   matches (no standalone GET-rules endpoint exists to fall back on).
# - anchor_context_requirements had zero authoring surface despite being a
#   real, FK-constrained, uniquely-keyed live table.
# - Deleting an anchor must cascade its rules and context requirements.

from app.models.enums import RoleType
from app.models.anchor import Anchor
from app.models.anchor_rule import AnchorRule
from app.models.anchor_context_requirement import AnchorContextRequirement

from .helpers import (
    make_user,
    make_org,
    make_experience,
    make_anchor,
    make_skill,
    make_skill_rule,
)


def test_nested_rules_expose_full_match_fields(auth_as, db, client):
    org = make_org(db)
    exp = make_experience(db, org_id=org.id)
    anchor = make_anchor(db, experience_id=exp.id)
    db.commit()

    auth_as(make_user(RoleType.admin, org_id=org.id))

    res = client.post(
        f"/api/anchors/{anchor.id}/rules",
        json={
            "match_verb_iri": "https://example.org/verbs/captured",
            "match_object_iri_prefix": "https://example.org/targets/",
            "require_target_instance_id": True,
        },
    )
    assert res.status_code == 201, res.text

    res = client.get(f"/api/anchors/experiences/{exp.id}")
    assert res.status_code == 200, res.text
    body = res.json()
    assert len(body) == 1
    rules = body[0]["rules"]
    assert len(rules) == 1
    assert rules[0]["match_verb_iri"] == "https://example.org/verbs/captured"
    assert rules[0]["match_object_iri_prefix"] == "https://example.org/targets/"
    assert rules[0]["require_target_instance_id"] is True


def test_context_requirement_crud_roundtrip(auth_as, db, client):
    org = make_org(db)
    exp = make_experience(db, org_id=org.id)
    anchor = make_anchor(db, experience_id=exp.id)
    skill = make_skill(db)
    make_skill_rule(db, skill.id)
    db.commit()

    auth_as(make_user(RoleType.admin, org_id=org.id))

    res = client.post(
        f"/api/anchors/{anchor.id}/context-requirements",
        json={
            "skill_id": str(skill.id),
            "dreyfus_level": "novice",
            "min_instruction_scaffolding": "explicit",
            "min_environment_ambiguity": "low",
        },
    )
    assert res.status_code == 201, res.text
    requirement_id = res.json()["id"]

    res = client.get(f"/api/anchors/{anchor.id}/context-requirements")
    assert res.status_code == 200, res.text
    assert len(res.json()) == 1
    assert res.json()[0]["skill_id"] == str(skill.id)

    res = client.delete(f"/api/anchors/context-requirements/{requirement_id}")
    assert res.status_code == 204, res.text

    res = client.get(f"/api/anchors/{anchor.id}/context-requirements")
    assert res.json() == []


def test_duplicate_context_requirement_conflicts(auth_as, db, client):
    org = make_org(db)
    exp = make_experience(db, org_id=org.id)
    anchor = make_anchor(db, experience_id=exp.id)
    skill = make_skill(db)
    make_skill_rule(db, skill.id)
    db.commit()

    auth_as(make_user(RoleType.admin, org_id=org.id))

    payload = {
        "skill_id": str(skill.id),
        "dreyfus_level": "novice",
        "min_instruction_scaffolding": "explicit",
        "min_environment_ambiguity": "low",
    }

    res = client.post(f"/api/anchors/{anchor.id}/context-requirements", json=payload)
    assert res.status_code == 201, res.text

    res = client.post(f"/api/anchors/{anchor.id}/context-requirements", json=payload)
    assert res.status_code == 409, res.text


def test_delete_anchor_cascades_rules_and_context_requirements(auth_as, db, client):
    org = make_org(db)
    exp = make_experience(db, org_id=org.id)
    anchor = make_anchor(db, experience_id=exp.id)
    skill = make_skill(db)
    make_skill_rule(db, skill.id)
    db.commit()

    auth_as(make_user(RoleType.admin, org_id=org.id))

    res = client.post(
        f"/api/anchors/{anchor.id}/rules",
        json={"match_verb_iri": "https://example.org/verbs/captured"},
    )
    assert res.status_code == 201, res.text
    rule_id = res.json()["id"]

    res = client.post(
        f"/api/anchors/{anchor.id}/context-requirements",
        json={
            "skill_id": str(skill.id),
            "dreyfus_level": "novice",
            "min_instruction_scaffolding": "explicit",
            "min_environment_ambiguity": "low",
        },
    )
    assert res.status_code == 201, res.text
    requirement_id = res.json()["id"]

    res = client.delete(f"/api/anchors/{anchor.id}")
    assert res.status_code == 204, res.text

    assert db.get(Anchor, anchor.id) is None
    assert db.get(AnchorRule, rule_id) is None
    assert db.get(AnchorContextRequirement, requirement_id) is None
