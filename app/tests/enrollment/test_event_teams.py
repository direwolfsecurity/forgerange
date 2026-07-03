#/app/tests/enrollment/test_event_teams.py
#
# Tier 2: Event <-> Team enrollment. Locks the org-isolation contract — an org
# can enroll its own teams into its own event, but NOT another org's team; and
# only super_admin manages platform events (which may enroll cross-org teams).

from app.models.enums import RoleType

from .helpers import make_user, make_org, make_event, make_team


def test_enroll_same_org_team_allowed(auth_as, db, client):
    org = make_org(db)
    event = make_event(db, org.id)
    team = make_team(db, org.id)
    db.commit()

    auth_as(make_user(RoleType.admin, org_id=org.id))

    res = client.post(
        f"/api/events/{event.id}/teams",
        json={"team_id": str(team.id)},
    )
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["event_id"] == str(event.id)
    assert body["team_id"] == str(team.id)
    assert body["status"] == "enrolled"


def test_enroll_cross_org_team_rejected(auth_as, db, client):
    # KEY CASE: org-A admin enrolling org-B's team into org-A's event.
    org_a = make_org(db)
    org_b = make_org(db)
    event_a = make_event(db, org_a.id)
    team_b = make_team(db, org_b.id)
    db.commit()

    auth_as(make_user(RoleType.admin, org_id=org_a.id))

    res = client.post(
        f"/api/events/{event_a.id}/teams",
        json={"team_id": str(team_b.id)},
    )
    assert res.status_code == 400, res.text
    assert "organization" in res.json()["detail"].lower()


def test_manage_other_org_event_denied(auth_as, db, client):
    # org-A admin can't even reach the enroll on org-B's event.
    org_a = make_org(db)
    org_b = make_org(db)
    event_b = make_event(db, org_b.id)
    team_b = make_team(db, org_b.id)
    db.commit()

    auth_as(make_user(RoleType.admin, org_id=org_a.id))

    res = client.post(
        f"/api/events/{event_b.id}/teams",
        json={"team_id": str(team_b.id)},
    )
    assert res.status_code == 403, res.text


def test_org_admin_cannot_manage_platform_event(auth_as, db, client):
    org = make_org(db)
    platform_event = make_event(db, None)
    team = make_team(db, org.id)
    db.commit()

    auth_as(make_user(RoleType.admin, org_id=org.id))

    res = client.post(
        f"/api/events/{platform_event.id}/teams",
        json={"team_id": str(team.id)},
    )
    assert res.status_code == 403, res.text


def test_super_admin_enrolls_cross_org_team_into_platform_event(auth_as, db, client):
    org_a = make_org(db)
    org_b = make_org(db)
    platform_event = make_event(db, None)
    team_a = make_team(db, org_a.id)
    team_b = make_team(db, org_b.id)
    db.commit()

    auth_as(make_user(RoleType.super_admin, org_id=None))

    r1 = client.post(
        f"/api/events/{platform_event.id}/teams", json={"team_id": str(team_a.id)}
    )
    r2 = client.post(
        f"/api/events/{platform_event.id}/teams", json={"team_id": str(team_b.id)}
    )
    assert r1.status_code == 201, r1.text
    assert r2.status_code == 201, r2.text


def test_enroll_is_idempotent_unique(auth_as, db, client):
    org = make_org(db)
    event = make_event(db, org.id)
    team = make_team(db, org.id)
    db.commit()

    auth_as(make_user(RoleType.admin, org_id=org.id))

    first = client.post(f"/api/events/{event.id}/teams", json={"team_id": str(team.id)})
    assert first.status_code == 201, first.text
    dupe = client.post(f"/api/events/{event.id}/teams", json={"team_id": str(team.id)})
    assert dupe.status_code == 409, dupe.text


def test_list_and_remove_event_team(auth_as, db, client):
    org = make_org(db)
    event = make_event(db, org.id)
    team = make_team(db, org.id)
    db.commit()

    auth_as(make_user(RoleType.admin, org_id=org.id))

    client.post(f"/api/events/{event.id}/teams", json={"team_id": str(team.id)})

    listed = client.get(f"/api/events/{event.id}/teams")
    assert listed.status_code == 200, listed.text
    assert {r["team_id"] for r in listed.json()} == {str(team.id)}

    removed = client.delete(f"/api/events/{event.id}/teams/{team.id}")
    assert removed.status_code == 204, removed.text

    after = client.get(f"/api/events/{event.id}/teams")
    assert after.json() == []


def test_list_event_teams_cross_org_denied(auth_as, db, client):
    org_a = make_org(db)
    org_b = make_org(db)
    event_b = make_event(db, org_b.id)
    db.commit()

    auth_as(make_user(RoleType.admin, org_id=org_a.id))

    res = client.get(f"/api/events/{event_b.id}/teams")
    assert res.status_code == 403, res.text
