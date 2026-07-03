#/app/tests/enrollment/test_events_auth.py
#
# Tier 1: events are tenant-scoped and capability-gated (event:read / event:manage
# via the secured helper). Platform (org_id NULL) events are super_admin-only.

from app.models.enums import RoleType

from .helpers import make_user, make_org, make_event


def test_org_admin_creates_own_org_event(auth_as, db, client):
    org = make_org(db)
    db.commit()

    auth_as(make_user(RoleType.admin, org_id=org.id))

    res = client.post("/api/events", json={"name": "Org Cup", "org_id": str(org.id)})
    assert res.status_code == 201, res.text
    assert res.json()["org_id"] == str(org.id)


def test_instructor_can_manage_own_org_event(auth_as, db, client):
    # Instructors hold event:manage — capability-gating lets them manage events,
    # not just admins (the point of moving off get_current_admin).
    org = make_org(db)
    db.commit()

    auth_as(make_user(RoleType.instructor, org_id=org.id))

    res = client.post("/api/events", json={"name": "Class CTF", "org_id": str(org.id)})
    assert res.status_code == 201, res.text


def test_org_admin_cannot_create_other_org_event(auth_as, db, client):
    org_a = make_org(db)
    org_b = make_org(db)
    db.commit()

    auth_as(make_user(RoleType.admin, org_id=org_a.id))

    res = client.post("/api/events", json={"name": "X", "org_id": str(org_b.id)})
    assert res.status_code == 403, res.text


def test_org_admin_cannot_create_platform_event(auth_as, db, client):
    org = make_org(db)
    db.commit()

    auth_as(make_user(RoleType.admin, org_id=org.id))

    # org_id omitted → platform event → super_admin only
    res = client.post("/api/events", json={"name": "Global Open"})
    assert res.status_code == 403, res.text


def test_super_admin_creates_platform_event(auth_as, db, client):
    auth_as(make_user(RoleType.super_admin, org_id=None))

    res = client.post("/api/events", json={"name": "Global Open"})
    assert res.status_code == 201, res.text
    assert res.json()["org_id"] is None


def test_org_admin_cannot_read_other_org_event(auth_as, db, client):
    org_a = make_org(db)
    org_b = make_org(db)
    event_b = make_event(db, org_b.id)
    db.commit()

    auth_as(make_user(RoleType.admin, org_id=org_a.id))

    res = client.get(f"/api/events/{event_b.id}")
    assert res.status_code == 403, res.text


def test_org_admin_cannot_delete_other_org_event(auth_as, db, client):
    org_a = make_org(db)
    org_b = make_org(db)
    event_b = make_event(db, org_b.id)
    db.commit()

    auth_as(make_user(RoleType.admin, org_id=org_a.id))

    res = client.delete(f"/api/events/{event_b.id}")
    assert res.status_code == 403, res.text


def test_list_events_scoped_to_org_plus_platform(auth_as, db, client):
    org_a = make_org(db)
    org_b = make_org(db)
    event_a = make_event(db, org_a.id)
    event_b = make_event(db, org_b.id)
    event_platform = make_event(db, None)
    db.commit()

    auth_as(make_user(RoleType.admin, org_id=org_a.id))

    res = client.get("/api/events")
    assert res.status_code == 200, res.text
    ids = {e["id"] for e in res.json()}
    assert str(event_a.id) in ids
    assert str(event_platform.id) in ids
    assert str(event_b.id) not in ids
