#/app/tests/anchors/test_anchors_archived_lock.py
#
# Anchor writes against an archived experience are rejected, the same way
# they are against an operational one (decision 2026-11-16). An archived
# experience is a closed record: to reuse its content, copy it.

import pytest

from app.models.anchor import Anchor
from app.models.anchor_rule import AnchorRule
from app.models.enums import RoleType

from .helpers import (
    make_user,
    make_org,
    make_experience,
    make_anchor,
    make_anchor_rule,
    make_anchor_context_requirement,
    make_skill,
    make_participant,
    make_award,
)

LOCK_MESSAGE = "Archived experiences are locked for editing."


def test_every_anchor_write_route_is_blocked_on_an_archived_experience(
    auth_as, db, client
):
    org = make_org(db)
    exp = make_experience(db, org_id=org.id, lifecycle_state="archived")
    anchor = make_anchor(db, experience_id=exp.id, name="Original")
    rule = make_anchor_rule(db, anchor_id=anchor.id)
    skill, other_skill = make_skill(db), make_skill(db)
    req = make_anchor_context_requirement(db, anchor_id=anchor.id, skill_id=skill.id)
    db.commit()
    auth_as(make_user(RoleType.admin, org_id=org.id))

    requirement = {
        "skill_id": str(other_skill.id),
        "dreyfus_level": "novice",
        "min_instruction_scaffolding": "none",
        "min_environment_ambiguity": "low",
    }
    calls = [
        ("post", "/api/anchors", {"experience_id": str(exp.id), "key": "a2", "name": "A2"}),
        ("patch", f"/api/anchors/{anchor.id}", {"name": "renamed"}),
        ("patch", f"/api/anchors/{anchor.id}", {"enabled": False}),
        ("post", f"/api/anchors/{anchor.id}/copy", None),
        ("delete", f"/api/anchors/{anchor.id}", None),
        ("post", f"/api/anchors/{anchor.id}/rules", {}),
        ("delete", f"/api/anchors/rules/{rule.id}", None),
        ("post", f"/api/anchors/{anchor.id}/context-requirements", requirement),
        ("delete", f"/api/anchors/context-requirements/{req.id}", None),
    ]
    for method, url, body in calls:
        kwargs = {"json": body} if body is not None else {}
        res = getattr(client, method)(url, **kwargs)
        assert res.status_code == 403, f"{method} {url}: {res.status_code} {res.text}"
        assert res.json()["detail"] == LOCK_MESSAGE

    # Nothing changed.
    db.expire_all()
    anchors = db.query(Anchor).filter(Anchor.experience_id == exp.id).all()
    assert [(a.name, a.enabled, a.version) for a in anchors] == [("Original", True, 1)]
    assert db.get(AnchorRule, rule.id) is not None


def test_archived_lock_wins_over_the_awarded_lock(auth_as, db, client):
    # An awarded anchor answers 409 "copy it" elsewhere; on an archived
    # experience copying is not on offer either, so the answer is the 403.
    org = make_org(db)
    exp = make_experience(db, org_id=org.id, lifecycle_state="archived")
    anchor = make_anchor(db, experience_id=exp.id)
    participant = make_participant(db, org_id=org.id)
    make_award(db, anchor_id=anchor.id, participant_id=participant.id)
    db.commit()
    auth_as(make_user(RoleType.admin, org_id=org.id))

    res = client.patch(f"/api/anchors/{anchor.id}", json={"name": "renamed"})
    assert res.status_code == 403, res.text
    assert res.json()["detail"] == LOCK_MESSAGE


def test_reads_still_work_on_an_archived_experience(auth_as, db, client):
    org = make_org(db)
    exp = make_experience(db, org_id=org.id, lifecycle_state="archived")
    anchor = make_anchor(db, experience_id=exp.id)
    db.commit()
    auth_as(make_user(RoleType.admin, org_id=org.id))

    res = client.get(f"/api/anchors/experiences/{exp.id}")
    assert res.status_code == 200, res.text
    assert [a["id"] for a in res.json()] == [str(anchor.id)]


@pytest.mark.parametrize("state", ["draft", "measurable", "publishable"])
def test_earlier_lifecycle_states_stay_editable(auth_as, db, client, state):
    org = make_org(db)
    exp = make_experience(db, org_id=org.id, lifecycle_state=state)
    anchor = make_anchor(db, experience_id=exp.id)
    db.commit()
    auth_as(make_user(RoleType.admin, org_id=org.id))

    res = client.patch(f"/api/anchors/{anchor.id}", json={"name": "renamed"})
    assert res.status_code == 200, res.text
