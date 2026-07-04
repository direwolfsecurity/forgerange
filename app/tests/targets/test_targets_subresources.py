#/app/tests/targets/test_targets_subresources.py
#
# Regression coverage for two bugs fixed alongside the targets-authoring UI:
# - TargetIndustry previously declared a `created_at` column that doesn't
#   exist in the live table, so GET/PUT .../industries would 500.
# - add_target_cve now accepts optional cvss_score/vector/summary, but only
#   applies them when creating a brand-new CVE row (never overwrites an
#   existing, possibly-shared CVE's score).

from app.models.enums import RoleType
from app.models.cve import CVE

from .helpers import make_user, make_org, make_target, make_industry, make_service


def test_industries_roundtrip_no_500(auth_as, db, client):
    org = make_org(db)
    target = make_target(db, org_id=org.id)
    industry = make_industry(db)
    db.commit()

    auth_as(make_user(RoleType.admin, org_id=org.id))

    res = client.put(
        f"/api/targets/{target.id}/industries",
        json={"industry_ids": [str(industry.id)]},
    )
    assert res.status_code == 200, res.text

    res = client.get(f"/api/targets/{target.id}/industries")
    assert res.status_code == 200, res.text
    ids = {row["id"] for row in res.json()}
    assert str(industry.id) in ids


def test_industries_write_allowed_for_instructor(auth_as, db, client):
    # Instructors hold content:write (alongside admin) as of the
    # instructor-authors-their-own-content decision.
    org = make_org(db)
    target = make_target(db, org_id=org.id)
    industry = make_industry(db)
    db.commit()

    auth_as(make_user(RoleType.instructor, org_id=org.id))

    res = client.put(
        f"/api/targets/{target.id}/industries",
        json={"industry_ids": [str(industry.id)]},
    )
    assert res.status_code == 200, res.text

    res = client.get(f"/api/targets/{target.id}/industries")
    assert res.status_code == 200, res.text


def test_services_roundtrip(auth_as, db, client):
    org = make_org(db)
    target = make_target(db, org_id=org.id)
    service = make_service(db)
    db.commit()

    auth_as(make_user(RoleType.admin, org_id=org.id))

    res = client.post(
        f"/api/targets/{target.id}/services",
        json={"service_id": str(service.id), "port": 8080},
    )
    assert res.status_code == 200, res.text

    res = client.get(f"/api/targets/{target.id}/services")
    assert res.status_code == 200, res.text
    services = res.json()
    assert len(services) == 1
    target_service_id = services[0]["id"]

    res = client.delete(f"/api/targets/{target.id}/services/{target_service_id}")
    assert res.status_code == 200, res.text

    res = client.get(f"/api/targets/{target.id}/services")
    assert res.json() == []


def test_cve_create_sets_score_on_new_cve_only(auth_as, db, client):
    org = make_org(db)
    target = make_target(db, org_id=org.id)
    db.commit()

    auth_as(make_user(RoleType.admin, org_id=org.id))

    res = client.post(
        f"/api/targets/{target.id}/cves",
        json={
            "cve_id": "CVE-2099-00001",
            "cvss_score": 9.8,
            "cvss_vector": "AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H",
            "summary": "test cve",
        },
    )
    assert res.status_code == 200, res.text

    cve = db.query(CVE).filter(CVE.cve_id == "CVE-2099-00001").first()
    assert cve is not None
    assert cve.cvss_score == 9.8
    assert cve.summary == "test cve"


def test_cve_reuse_does_not_overwrite_score(auth_as, db, client):
    org = make_org(db)
    target_a = make_target(db, org_id=org.id)
    target_b = make_target(db, org_id=org.id)
    db.commit()

    auth_as(make_user(RoleType.admin, org_id=org.id))

    res = client.post(
        f"/api/targets/{target_a.id}/cves",
        json={"cve_id": "CVE-2099-00002", "cvss_score": 7.5},
    )
    assert res.status_code == 200, res.text

    res = client.post(
        f"/api/targets/{target_b.id}/cves",
        json={"cve_id": "CVE-2099-00002", "cvss_score": 3.1},
    )
    assert res.status_code == 200, res.text

    cve = db.query(CVE).filter(CVE.cve_id == "CVE-2099-00002").first()
    assert cve.cvss_score == 7.5
