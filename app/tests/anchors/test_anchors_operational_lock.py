#/app/tests/anchors/test_anchors_operational_lock.py
#
# The Authoring Spine states every facet (anchors included) locks for
# editing once an experience is operational, but until this slice NOTHING
# in the anchor/rule/context-requirement routes enforced it — only the
# frontend's policy-driven FacetEditor happened to hide the one entry point
# that existed. These tests lock in server-side enforcement.

from app.models.enums import RoleType

from .helpers import (
    make_user,
    make_org,
    make_experience,
    make_anchor,
    make_anchor_rule,
    make_anchor_context_requirement,
    make_skill,
)

LOCK_MESSAGE = "Operational experiences are locked for editing."


def test_writes_blocked_on_operational_experience(auth_as, db, client):
    org = make_org(db)
    exp = make_experience(db, org_id=org.id, lifecycle_state="operational")
    anchor = make_anchor(db, experience_id=exp.id)
    rule = make_anchor_rule(db, anchor_id=anchor.id)
    skill = make_skill(db)
    db.commit()

    auth_as(make_user(RoleType.admin, org_id=org.id))

    res = client.post(
        "/api/anchors",
        json={"experience_id": str(exp.id), "key": "a2", "name": "A2"},
    )
    assert res.status_code == 403, res.text
    assert res.json()["detail"] == LOCK_MESSAGE

    res = client.patch(f"/api/anchors/{anchor.id}", json={"name": "renamed"})
    assert res.status_code == 403, res.text
    assert res.json()["detail"] == LOCK_MESSAGE

    res = client.post(f"/api/anchors/{anchor.id}/rules", json={})
    assert res.status_code == 403, res.text
    assert res.json()["detail"] == LOCK_MESSAGE

    res = client.delete(f"/api/anchors/rules/{rule.id}")
    assert res.status_code == 403, res.text
    assert res.json()["detail"] == LOCK_MESSAGE

    res = client.post(
        f"/api/anchors/{anchor.id}/context-requirements",
        json={
            "skill_id": str(skill.id),
            "dreyfus_level": "novice",
            "min_instruction_scaffolding": "none",
            "min_environment_ambiguity": "low",
        },
    )
    assert res.status_code == 403, res.text
    assert res.json()["detail"] == LOCK_MESSAGE

    res = client.delete(f"/api/anchors/{anchor.id}")
    assert res.status_code == 403, res.text
    assert res.json()["detail"] == LOCK_MESSAGE


def test_context_requirement_delete_blocked_on_operational_experience(
    auth_as, db, client
):
    # The one anchor write route the test above does not exercise.
    org = make_org(db)
    exp = make_experience(db, org_id=org.id, lifecycle_state="operational")
    anchor = make_anchor(db, experience_id=exp.id)
    skill = make_skill(db)
    req = make_anchor_context_requirement(db, anchor_id=anchor.id, skill_id=skill.id)
    db.commit()

    auth_as(make_user(RoleType.admin, org_id=org.id))

    res = client.delete(f"/api/anchors/context-requirements/{req.id}")
    assert res.status_code == 403, res.text
    assert res.json()["detail"] == LOCK_MESSAGE

    # Still there.
    res = client.get(f"/api/anchors/{anchor.id}/context-requirements")
    assert res.status_code == 200, res.text
    assert [r["id"] for r in res.json()] == [str(req.id)]


def test_reads_unaffected_on_operational_experience(auth_as, db, client):
    org = make_org(db)
    exp = make_experience(db, org_id=org.id, lifecycle_state="operational")
    anchor = make_anchor(db, experience_id=exp.id)
    db.commit()

    auth_as(make_user(RoleType.admin, org_id=org.id))

    res = client.get(f"/api/anchors/experiences/{exp.id}")
    assert res.status_code == 200, res.text

    res = client.get(f"/api/anchors/{anchor.id}/context-requirements")
    assert res.status_code == 200, res.text


def test_writes_unaffected_on_draft_experience(auth_as, db, client):
    org = make_org(db)
    exp = make_experience(db, org_id=org.id, lifecycle_state="draft")
    db.commit()

    auth_as(make_user(RoleType.admin, org_id=org.id))

    res = client.post(
        "/api/anchors",
        json={"experience_id": str(exp.id), "key": "a1", "name": "A1"},
    )
    assert res.status_code == 201, res.text
