#/app/tests/targets/test_targets_capabilities.py
#
# Targets carry a coarse org-membership check (assert_org_context_or_
# platform_admin) plus a per-object org-ownership check
# (_assert_can_read_target / _assert_can_write_target), but until this slice
# had NO role/capability gate at all. These tests lock in the new
# content:read / content:write gate and prove it's additive to, not a
# replacement for, the existing per-object org-boundary logic.

from app.models.enums import RoleType

from .helpers import make_user, make_org, make_target


def test_player_cannot_list_targets(auth_as, db, client):
    org = make_org(db)
    db.commit()

    auth_as(make_user(RoleType.player, org_id=org.id))

    res = client.get("/api/targets")
    assert res.status_code == 403, res.text


def test_observer_cannot_create_target(auth_as, db, client):
    org = make_org(db)
    db.commit()

    auth_as(make_user(RoleType.observer, org_id=org.id))

    res = client.post("/api/targets", json={"name": "T1", "target_type": "vm"})
    assert res.status_code == 403, res.text


def test_instructor_can_list_and_read_targets(auth_as, db, client):
    org = make_org(db)
    target = make_target(db, org_id=org.id)
    db.commit()

    auth_as(make_user(RoleType.instructor, org_id=org.id))

    res = client.get("/api/targets")
    assert res.status_code == 200, res.text

    res = client.get(f"/api/targets/{target.id}")
    assert res.status_code == 200, res.text


def test_instructor_can_create_update_delete_target(auth_as, db, client):
    # Instructors author their own content: content:write is granted to
    # instructor alongside admin (not admin-only).
    org = make_org(db)
    db.commit()

    auth_as(make_user(RoleType.instructor, org_id=org.id))

    res = client.post("/api/targets", json={"name": "T1", "target_type": "vm"})
    assert res.status_code == 200, res.text
    target_id = res.json()["id"]
    assert res.json()["org_id"] == str(org.id)

    res = client.put(f"/api/targets/{target_id}", json={"name": "T1-renamed"})
    assert res.status_code == 200, res.text
    assert res.json()["name"] == "T1-renamed"

    res = client.delete(f"/api/targets/{target_id}")
    assert res.status_code == 200, res.text


def test_instructor_cannot_write_other_org_target(auth_as, db, client):
    org_a = make_org(db)
    org_b = make_org(db)
    target_b = make_target(db, org_id=org_b.id)
    db.commit()

    auth_as(make_user(RoleType.instructor, org_id=org_a.id))

    res = client.put(f"/api/targets/{target_b.id}", json={"name": "hijacked"})
    assert res.status_code == 404, res.text

    res = client.delete(f"/api/targets/{target_b.id}")
    assert res.status_code == 404, res.text


def test_instructor_cannot_write_global_target(auth_as, db, client):
    org = make_org(db)
    global_target = make_target(db, org_id=None)
    db.commit()

    auth_as(make_user(RoleType.instructor, org_id=org.id))

    res = client.put(f"/api/targets/{global_target.id}", json={"name": "hijacked"})
    assert res.status_code == 403, res.text
    assert "platform administrators" in res.json()["detail"]


def test_admin_can_create_update_delete_target(auth_as, db, client):
    org = make_org(db)
    db.commit()

    auth_as(make_user(RoleType.admin, org_id=org.id))

    res = client.post("/api/targets", json={"name": "T1", "target_type": "vm"})
    assert res.status_code == 200, res.text
    target_id = res.json()["id"]
    assert res.json()["org_id"] == str(org.id)

    res = client.put(f"/api/targets/{target_id}", json={"name": "T1-renamed"})
    assert res.status_code == 200, res.text
    assert res.json()["name"] == "T1-renamed"

    res = client.delete(f"/api/targets/{target_id}")
    assert res.status_code == 200, res.text


def test_admin_cannot_write_other_org_target(auth_as, db, client):
    org_a = make_org(db)
    org_b = make_org(db)
    target_b = make_target(db, org_id=org_b.id)
    db.commit()

    auth_as(make_user(RoleType.admin, org_id=org_a.id))

    res = client.put(f"/api/targets/{target_b.id}", json={"name": "hijacked"})
    assert res.status_code == 404, res.text

    res = client.delete(f"/api/targets/{target_b.id}")
    assert res.status_code == 404, res.text


def test_admin_cannot_write_global_target(auth_as, db, client):
    org = make_org(db)
    global_target = make_target(db, org_id=None)
    db.commit()

    auth_as(make_user(RoleType.admin, org_id=org.id))

    res = client.put(f"/api/targets/{global_target.id}", json={"name": "hijacked"})
    assert res.status_code == 403, res.text
    assert "platform administrators" in res.json()["detail"]


def test_super_admin_bypasses_all(auth_as, db, client):
    org = make_org(db)
    org_target = make_target(db, org_id=org.id)
    global_target = make_target(db, org_id=None)
    db.commit()

    auth_as(make_user(RoleType.super_admin, org_id=None))

    res = client.get(f"/api/targets/{org_target.id}")
    assert res.status_code == 200, res.text

    res = client.put(f"/api/targets/{global_target.id}", json={"name": "renamed-by-super"})
    assert res.status_code == 200, res.text
