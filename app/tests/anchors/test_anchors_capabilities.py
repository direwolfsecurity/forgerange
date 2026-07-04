#/app/tests/anchors/test_anchors_capabilities.py
#
# Anchor/rule/context-requirement routes previously gated on role-literal
# require_roles(admin, instructor) with no capability check at all. These
# tests lock in the migration to content:read/content:write, and prove the
# org-boundary check (require_same_org) still composes correctly underneath
# the new capability gate — same pattern as app/tests/targets/.

from app.models.enums import RoleType

from .helpers import make_user, make_org, make_experience, make_anchor


def test_player_cannot_list_anchors(auth_as, db, client):
    org = make_org(db)
    exp = make_experience(db, org_id=org.id)
    db.commit()

    auth_as(make_user(RoleType.player, org_id=org.id))

    res = client.get(f"/api/anchors/experiences/{exp.id}")
    assert res.status_code == 403, res.text


def test_observer_cannot_create_anchor(auth_as, db, client):
    org = make_org(db)
    exp = make_experience(db, org_id=org.id)
    db.commit()

    auth_as(make_user(RoleType.observer, org_id=org.id))

    res = client.post(
        "/api/anchors",
        json={"experience_id": str(exp.id), "key": "a1", "name": "Anchor 1"},
    )
    assert res.status_code == 403, res.text


def test_instructor_can_read_and_write_anchors(auth_as, db, client):
    org = make_org(db)
    exp = make_experience(db, org_id=org.id)
    db.commit()

    auth_as(make_user(RoleType.instructor, org_id=org.id))

    res = client.get(f"/api/anchors/experiences/{exp.id}")
    assert res.status_code == 200, res.text

    res = client.post(
        "/api/anchors",
        json={"experience_id": str(exp.id), "key": "a1", "name": "Anchor 1"},
    )
    assert res.status_code == 201, res.text
    anchor_id = res.json()["id"]

    res = client.patch(f"/api/anchors/{anchor_id}", json={"name": "Renamed"})
    assert res.status_code == 200, res.text
    assert res.json()["name"] == "Renamed"

    res = client.post(
        f"/api/anchors/{anchor_id}/rules",
        json={"match_verb_iri": "https://example.org/verbs/captured"},
    )
    assert res.status_code == 201, res.text
    rule_id = res.json()["id"]

    res = client.delete(f"/api/anchors/rules/{rule_id}")
    assert res.status_code == 204, res.text

    res = client.delete(f"/api/anchors/{anchor_id}")
    assert res.status_code == 204, res.text


def test_admin_can_read_and_write_anchors(auth_as, db, client):
    org = make_org(db)
    exp = make_experience(db, org_id=org.id)
    db.commit()

    auth_as(make_user(RoleType.admin, org_id=org.id))

    res = client.post(
        "/api/anchors",
        json={"experience_id": str(exp.id), "key": "a1", "name": "Anchor 1"},
    )
    assert res.status_code == 201, res.text


def test_instructor_cannot_write_other_org_anchor(auth_as, db, client):
    org_a = make_org(db)
    org_b = make_org(db)
    exp_b = make_experience(db, org_id=org_b.id)
    anchor_b = make_anchor(db, experience_id=exp_b.id)
    db.commit()

    auth_as(make_user(RoleType.instructor, org_id=org_a.id))

    res = client.patch(f"/api/anchors/{anchor_b.id}", json={"name": "hijacked"})
    assert res.status_code == 404, res.text

    res = client.delete(f"/api/anchors/{anchor_b.id}")
    assert res.status_code == 404, res.text

    res = client.post(
        "/api/anchors",
        json={"experience_id": str(exp_b.id), "key": "a2", "name": "hijack"},
    )
    # require_same_org 404s (not 403) to avoid leaking cross-org existence,
    # same as require_same_org's documented behavior elsewhere.
    assert res.status_code == 404, res.text

    res = client.post(f"/api/anchors/{anchor_b.id}/rules", json={})
    assert res.status_code == 404, res.text


def test_super_admin_bypasses_org_boundary(auth_as, db, client):
    org = make_org(db)
    exp = make_experience(db, org_id=org.id)
    anchor = make_anchor(db, experience_id=exp.id)
    db.commit()

    auth_as(make_user(RoleType.super_admin, org_id=None))

    res = client.get(f"/api/anchors/experiences/{exp.id}")
    assert res.status_code == 200, res.text

    res = client.patch(f"/api/anchors/{anchor.id}", json={"name": "renamed-by-super"})
    assert res.status_code == 200, res.text
