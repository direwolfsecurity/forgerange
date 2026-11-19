# An anchor with no rule can never be awarded, so an experience cannot go
# operational while an enabled anchor has none (422). Disabled (retired)
# anchors are ignored. Validation itself is stubbed: this is only about the
# rule check at the transition.

from app.models.enums import RoleType

from .helpers import (
    make_anchor,
    make_anchor_rule,
    make_experience,
    make_org,
    make_real_user,
)


def _stub_validation(monkeypatch):
    monkeypatch.setattr(
        "app.routes.experience_lifecycle.validate_experience",
        lambda db, experience_id: {"can_enter": {"operational": True}},
    )


def _go_operational(client, exp_id):
    return client.post(
        f"/api/experiences/{exp_id}/lifecycle/transition",
        json={"to_state": "operational"},
    )


def test_operational_is_refused_while_an_enabled_anchor_has_no_rule(
    client, auth_as, db, monkeypatch
):
    _stub_validation(monkeypatch)
    org = make_org(db)
    exp = make_experience(db, org_id=org.id, lifecycle_state="publishable")
    ruled = make_anchor(db, exp.id, key="ruled")
    make_anchor_rule(db, ruled.id, match_verb_iri="urn:verb:x")
    make_anchor(db, exp.id, key="bare")
    auth_as(make_real_user(db, RoleType.instructor, org.id))

    r = _go_operational(client, exp.id)

    assert r.status_code == 422, r.text
    detail = r.json()["detail"]
    assert detail["error"] == "anchors_without_rules"
    assert detail["anchors"] == ["bare"]


def test_operational_is_allowed_once_every_enabled_anchor_has_a_rule(
    client, auth_as, db, monkeypatch
):
    _stub_validation(monkeypatch)
    org = make_org(db)
    exp = make_experience(db, org_id=org.id, lifecycle_state="publishable")
    anchor = make_anchor(db, exp.id, key="a")
    make_anchor_rule(db, anchor.id, match_verb_iri="urn:verb:x")
    retired = make_anchor(db, exp.id, key="old")
    retired.enabled = False  # a retired version needs no rule
    db.flush()
    auth_as(make_real_user(db, RoleType.instructor, org.id))

    r = _go_operational(client, exp.id)

    assert r.status_code == 200, r.text


def test_an_experience_with_no_anchors_is_not_blocked(
    client, auth_as, db, monkeypatch
):
    _stub_validation(monkeypatch)
    org = make_org(db)
    exp = make_experience(db, org_id=org.id, lifecycle_state="publishable")
    auth_as(make_real_user(db, RoleType.instructor, org.id))

    assert _go_operational(client, exp.id).status_code == 200
