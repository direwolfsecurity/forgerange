#/app/tests/anchors/test_experience_out_lock_fields.py
#
# The anchors UI decides "locked" from GET /api/experiences/{id}
# .lifecycle_state. ExperienceOut used to omit it (plus org_id and
# updated_at), so the UI lock could never engage. These tests pin the
# response contract the frontend depends on.

from app.models.enums import RoleType

from .helpers import make_user, make_org, make_experience


def test_experience_out_exposes_lifecycle_org_and_updated_at(auth_as, db, client):
    org = make_org(db)
    exp = make_experience(db, org_id=org.id, lifecycle_state="operational")
    db.commit()

    auth_as(make_user(RoleType.admin, org_id=org.id))

    res = client.get(f"/api/experiences/{exp.id}")
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["lifecycle_state"] == "operational"
    assert body["org_id"] == str(org.id)
    assert body["updated_at"]
    assert "lifecycle_updated_at" not in body


def test_experience_list_exposes_lifecycle_state(auth_as, db, client):
    org = make_org(db)
    exp = make_experience(db, org_id=org.id, lifecycle_state="measurable")
    db.commit()

    auth_as(make_user(RoleType.admin, org_id=org.id))

    res = client.get("/api/experiences/")
    assert res.status_code == 200, res.text
    row = next(r for r in res.json() if r["id"] == str(exp.id))
    assert row["lifecycle_state"] == "measurable"
    assert row["org_id"] == str(org.id)


def test_lifecycle_state_is_an_enum_in_openapi(client):
    schemas = client.get("/openapi.json").json()["components"]["schemas"]
    ref = schemas["ExperienceOut"]["properties"]["lifecycle_state"]["$ref"]
    assert schemas[ref.rsplit("/", 1)[-1]]["enum"] == [
        "draft",
        "measurable",
        "publishable",
        "operational",
        "archived",
    ]
