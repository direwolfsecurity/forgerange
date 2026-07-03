#/app/tests/enrollment/test_experience_participants.py
#
# Tier 0: experience-level enrollment API on the secured helper. Locks the
# org-isolation contract for the new routes — an org admin can enroll within
# their own org but not across orgs; super_admin is unconstrained.

from app.models.enums import RoleType

from .helpers import make_user, make_org, make_experience, make_participant


def test_enroll_same_org_allowed(auth_as, db, client):
    org = make_org(db)
    exp = make_experience(db, org.id)
    participant = make_participant(db, org.id)
    db.commit()

    auth_as(make_user(RoleType.admin, org_id=org.id))

    res = client.post(
        "/api/experience-participants/",
        json={
            "experience_id": str(exp.id),
            "participant_id": str(participant.id),
            "role": "player",
        },
    )
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["experience_id"] == str(exp.id)
    assert body["participant_id"] == str(participant.id)


def test_enroll_cross_org_participant_denied(auth_as, db, client):
    org_a = make_org(db)
    org_b = make_org(db)
    exp_a = make_experience(db, org_a.id)
    participant_b = make_participant(db, org_b.id)
    db.commit()

    # Caller is an org-A admin trying to enroll org-B's participant.
    auth_as(make_user(RoleType.admin, org_id=org_a.id))

    res = client.post(
        "/api/experience-participants/",
        json={
            "experience_id": str(exp_a.id),
            "participant_id": str(participant_b.id),
            "role": "player",
        },
    )
    # require_same_org hides cross-org existence with 404.
    assert res.status_code == 404, res.text


def test_enroll_other_org_experience_denied(auth_as, db, client):
    org_a = make_org(db)
    org_b = make_org(db)
    exp_b = make_experience(db, org_b.id)
    participant_b = make_participant(db, org_b.id)
    db.commit()

    auth_as(make_user(RoleType.admin, org_id=org_a.id))

    res = client.post(
        "/api/experience-participants/",
        json={
            "experience_id": str(exp_b.id),
            "participant_id": str(participant_b.id),
            "role": "player",
        },
    )
    assert res.status_code == 404, res.text


def test_super_admin_can_enroll_any_org(auth_as, db, client):
    org = make_org(db)
    exp = make_experience(db, org.id)
    participant = make_participant(db, org.id)
    db.commit()

    auth_as(make_user(RoleType.super_admin, org_id=None))

    res = client.post(
        "/api/experience-participants/",
        json={
            "experience_id": str(exp.id),
            "participant_id": str(participant.id),
            "role": "player",
        },
    )
    assert res.status_code == 201, res.text


def test_list_scoped_to_caller_org(auth_as, db, client):
    org_a = make_org(db)
    org_b = make_org(db)
    exp_a = make_experience(db, org_a.id)
    exp_b = make_experience(db, org_b.id)
    p_a = make_participant(db, org_a.id)
    p_b = make_participant(db, org_b.id)

    from app.models.experience_participant import ExperienceParticipant

    db.add(ExperienceParticipant(experience_id=exp_a.id, participant_id=p_a.id, role="player"))
    db.add(ExperienceParticipant(experience_id=exp_b.id, participant_id=p_b.id, role="player"))
    db.commit()

    auth_as(make_user(RoleType.admin, org_id=org_a.id))

    res = client.get("/api/experience-participants/")
    assert res.status_code == 200, res.text
    rows = res.json()
    exp_ids = {r["experience_id"] for r in rows}
    assert str(exp_a.id) in exp_ids
    assert str(exp_b.id) not in exp_ids
