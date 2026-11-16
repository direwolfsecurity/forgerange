#/app/tests/anchors/test_experience_update.py
#
# PUT /api/experiences/{id} used to raise AttributeError (500) on every call:
# the handler read payload.org_id, which ExperienceUpdate does not define.

from app.models.enums import RoleType

from .helpers import make_user, make_org, make_experience


def test_put_updates_fields_and_returns_experience(auth_as, db, client):
    org = make_org(db)
    exp = make_experience(db, org_id=org.id, name="before")
    db.commit()

    auth_as(make_user(RoleType.admin, org_id=org.id))

    res = client.put(
        f"/api/experiences/{exp.id}",
        json={"name": "after", "description": "changed"},
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["name"] == "after"
    assert body["description"] == "changed"
    assert body["lifecycle_state"] == "draft"
    assert body["org_id"] == str(org.id)

    res = client.get(f"/api/experiences/{exp.id}")
    assert res.json()["name"] == "after"


def test_put_cannot_reassign_org(auth_as, db, client):
    org = make_org(db)
    other = make_org(db)
    exp = make_experience(db, org_id=org.id)
    db.commit()

    auth_as(make_user(RoleType.admin, org_id=org.id))

    res = client.put(
        f"/api/experiences/{exp.id}",
        json={"name": "renamed", "org_id": str(other.id)},
    )
    assert res.status_code == 200, res.text
    assert res.json()["org_id"] == str(org.id)


def test_put_other_org_is_rejected(auth_as, db, client):
    org = make_org(db)
    other = make_org(db)
    exp = make_experience(db, org_id=other.id)
    db.commit()

    auth_as(make_user(RoleType.admin, org_id=org.id))

    res = client.put(f"/api/experiences/{exp.id}", json={"name": "x"})
    assert res.status_code in (403, 404), res.text
