#/app/tests/anchors/test_anchor_award_immutability.py
#
# Evidence-based lock (migration 006). Once any award exists against an
# anchor it is immutable — definition, rules and context requirements — and
# edits go to a copy that carries lineage back to the original. This is
# independent of the operational lock (test_anchors_operational_lock.py),
# which still applies.
#
# Three layers are pinned here: the API guard (409), the copy endpoint, and
# the database triggers that hold the rule against direct SQL.

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.core.policies import ANCHOR_AWARDED_LOCK_MESSAGE
from app.models.anchor import Anchor
from app.models.anchor_award import AnchorAward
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


def _awarded_anchor(db, lifecycle_state="draft"):
    """An anchor with one rule, one context requirement and one award."""
    org = make_org(db)
    exp = make_experience(db, org_id=org.id, lifecycle_state=lifecycle_state)
    anchor = make_anchor(db, experience_id=exp.id, key="scan", name="Scan")
    rule = make_anchor_rule(db, anchor_id=anchor.id, match_verb_iri="urn:verb:scan")
    skill = make_skill(db)
    req = make_anchor_context_requirement(db, anchor_id=anchor.id, skill_id=skill.id)
    participant = make_participant(db, org_id=org.id)
    award = make_award(db, anchor_id=anchor.id, participant_id=participant.id)
    db.commit()
    return org, exp, anchor, rule, skill, req, participant, award


# ---------------------------------------------------------------------------
# API guard
# ---------------------------------------------------------------------------

def test_every_write_route_rejects_an_awarded_anchor(auth_as, db, client):
    org, exp, anchor, rule, skill, req, _, _ = _awarded_anchor(db)
    other_skill = make_skill(db)
    db.commit()
    auth_as(make_user(RoleType.admin, org_id=org.id))

    calls = [
        ("patch", f"/api/anchors/{anchor.id}", {"name": "renamed"}),
        ("delete", f"/api/anchors/{anchor.id}", None),
        ("post", f"/api/anchors/{anchor.id}/rules", {}),
        ("delete", f"/api/anchors/rules/{rule.id}", None),
        (
            "post",
            f"/api/anchors/{anchor.id}/context-requirements",
            {
                "skill_id": str(other_skill.id),
                "dreyfus_level": "novice",
                "min_instruction_scaffolding": "none",
                "min_environment_ambiguity": "low",
            },
        ),
        ("delete", f"/api/anchors/context-requirements/{req.id}", None),
    ]
    for method, url, body in calls:
        kwargs = {"json": body} if body is not None else {}
        res = getattr(client, method)(url, **kwargs)
        assert res.status_code == 409, f"{method} {url}: {res.status_code} {res.text}"
        assert res.json()["detail"] == ANCHOR_AWARDED_LOCK_MESSAGE

    # Nothing changed.
    db.expire_all()
    assert db.get(Anchor, anchor.id).name == "Scan"
    assert db.get(AnchorRule, rule.id) is not None


def test_unawarded_anchor_is_still_editable(auth_as, db, client):
    org = make_org(db)
    exp = make_experience(db, org_id=org.id)
    anchor = make_anchor(db, experience_id=exp.id)
    db.commit()
    auth_as(make_user(RoleType.admin, org_id=org.id))

    res = client.patch(f"/api/anchors/{anchor.id}", json={"name": "renamed"})
    assert res.status_code == 200, res.text
    assert res.json()["has_awards"] is False
    assert res.json()["version"] == 1
    assert res.json()["source_anchor_id"] is None

    res = client.delete(f"/api/anchors/{anchor.id}")
    assert res.status_code == 204, res.text


def test_awarded_anchor_can_be_disabled_but_nothing_else(auth_as, db, client):
    org, exp, anchor, *_ = _awarded_anchor(db)
    auth_as(make_user(RoleType.admin, org_id=org.id))

    res = client.patch(f"/api/anchors/{anchor.id}", json={"enabled": False})
    assert res.status_code == 200, res.text
    assert res.json()["enabled"] is False
    assert res.json()["has_awards"] is True

    res = client.patch(
        f"/api/anchors/{anchor.id}", json={"enabled": True, "name": "sneaky"}
    )
    assert res.status_code == 409, res.text


def test_list_reports_has_awards_and_lineage(auth_as, db, client):
    org, exp, anchor, *_ = _awarded_anchor(db)
    plain = make_anchor(db, experience_id=exp.id, key="other")
    db.commit()
    auth_as(make_user(RoleType.admin, org_id=org.id))

    res = client.get(f"/api/anchors/experiences/{exp.id}")
    assert res.status_code == 200, res.text
    by_id = {a["id"]: a for a in res.json()}
    assert by_id[str(anchor.id)]["has_awards"] is True
    assert by_id[str(plain.id)]["has_awards"] is False


def test_operational_lock_still_wins(auth_as, db, client):
    org, exp, anchor, *_ = _awarded_anchor(db, lifecycle_state="operational")
    auth_as(make_user(RoleType.admin, org_id=org.id))

    res = client.patch(f"/api/anchors/{anchor.id}", json={"name": "renamed"})
    assert res.status_code == 403, res.text

    res = client.post(f"/api/anchors/{anchor.id}/copy")
    assert res.status_code == 403, res.text


# ---------------------------------------------------------------------------
# Copy
# ---------------------------------------------------------------------------

def test_copy_creates_next_version_and_retires_the_original(auth_as, db, client):
    org, exp, anchor, rule, skill, req, participant, award = _awarded_anchor(db)
    auth_as(make_user(RoleType.admin, org_id=org.id))

    res = client.post(f"/api/anchors/{anchor.id}/copy")
    assert res.status_code == 201, res.text
    copy = res.json()

    # Lineage: same key, next version, points at the original.
    assert copy["id"] != str(anchor.id)
    assert copy["key"] == "scan"
    assert copy["name"] == "Scan"
    assert copy["version"] == 2
    assert copy["source_anchor_id"] == str(anchor.id)
    assert copy["enabled"] is True
    assert copy["has_awards"] is False

    # Rules and context requirements were duplicated, not moved.
    assert [r["match_verb_iri"] for r in copy["rules"]] == ["urn:verb:scan"]
    assert copy["rules"][0]["id"] != str(rule.id)
    res = client.get(f"/api/anchors/{copy['id']}/context-requirements")
    assert [r["skill_id"] for r in res.json()] == [str(skill.id)]
    assert res.json()[0]["id"] != str(req.id)

    # The original is retired, untouched otherwise, and keeps its award.
    db.expire_all()
    original = db.get(Anchor, anchor.id)
    assert original.enabled is False
    assert original.version == 1
    assert [r.id for r in original.rules] == [rule.id]
    assert db.get(AnchorAward, award.id).anchor_id == anchor.id

    # The copy is editable; the original still is not.
    res = client.patch(f"/api/anchors/{copy['id']}", json={"name": "Scan v2"})
    assert res.status_code == 200, res.text
    res = client.patch(f"/api/anchors/{anchor.id}", json={"name": "nope"})
    assert res.status_code == 409, res.text


def test_retired_anchor_cannot_be_copied_or_reenabled(auth_as, db, client):
    org, exp, anchor, *_ = _awarded_anchor(db)
    auth_as(make_user(RoleType.admin, org_id=org.id))

    assert client.post(f"/api/anchors/{anchor.id}/copy").status_code == 201

    res = client.post(f"/api/anchors/{anchor.id}/copy")
    assert res.status_code == 409, res.text

    # The copy holds the key now.
    res = client.patch(f"/api/anchors/{anchor.id}", json={"enabled": True})
    assert res.status_code == 409, res.text


def test_copy_chain_increments_version(auth_as, db, client):
    org = make_org(db)
    exp = make_experience(db, org_id=org.id)
    anchor = make_anchor(db, experience_id=exp.id, key="k")
    db.commit()
    auth_as(make_user(RoleType.admin, org_id=org.id))

    v2 = client.post(f"/api/anchors/{anchor.id}/copy").json()
    v3 = client.post(f"/api/anchors/{v2['id']}/copy").json()
    assert (v2["version"], v3["version"]) == (2, 3)
    assert v3["source_anchor_id"] == v2["id"]

    # An anchor that later versions point back at cannot be deleted.
    res = client.delete(f"/api/anchors/{v2['id']}")
    assert res.status_code == 409, res.text

    # A new anchor may not reuse a key a live version holds.
    res = client.post(
        "/api/anchors",
        json={"experience_id": str(exp.id), "key": "k", "name": "dup"},
    )
    assert res.status_code == 409, res.text


def test_copy_is_tenant_isolated(auth_as, db, client):
    org, exp, anchor, *_ = _awarded_anchor(db)
    other = make_org(db)
    db.commit()
    auth_as(make_user(RoleType.admin, org_id=other.id))

    res = client.post(f"/api/anchors/{anchor.id}/copy")
    assert res.status_code == 404, res.text


def test_copy_requires_content_write(auth_as, db, client):
    org, exp, anchor, *_ = _awarded_anchor(db)
    auth_as(make_user(RoleType.player, org_id=org.id))

    res = client.post(f"/api/anchors/{anchor.id}/copy")
    assert res.status_code == 403, res.text


# ---------------------------------------------------------------------------
# Database triggers: the rule holds against direct SQL
# ---------------------------------------------------------------------------

def _rejected(db, sql, **params):
    """Run SQL in a savepoint and report whether the database refused it."""
    savepoint = db.begin_nested()
    try:
        db.execute(text(sql), params)
        db.flush()
    except DBAPIError as exc:
        savepoint.rollback()
        return str(exc.orig)
    savepoint.rollback()
    return None


def test_db_rejects_update_and_delete_of_awarded_anchor(db):
    org, exp, anchor, rule, skill, req, participant, award = _awarded_anchor(db)

    err = _rejected(
        db, "UPDATE forgerange.anchors SET name = 'x' WHERE id = :id", id=anchor.id
    )
    assert err and "immutable" in err

    err = _rejected(db, "DELETE FROM forgerange.anchors WHERE id = :id", id=anchor.id)
    assert err and "immutable" in err

    # Deleting the experience would cascade to the anchor: refused too.
    err = _rejected(db, "DELETE FROM forgerange.experiences WHERE id = :id", id=exp.id)
    assert err and "immutable" in err

    # Retiring is the one permitted change.
    assert (
        _rejected(
            db,
            "UPDATE forgerange.anchors SET enabled = false WHERE id = :id",
            id=anchor.id,
        )
        is None
    )


def test_db_rejects_changes_to_rules_and_requirements_of_awarded_anchor(db):
    org, exp, anchor, rule, skill, req, participant, award = _awarded_anchor(db)

    for sql, params in [
        ("INSERT INTO forgerange.anchor_rules (anchor_id) VALUES (:id)", {"id": anchor.id}),
        ("UPDATE forgerange.anchor_rules SET match_verb_iri = 'x' WHERE id = :id", {"id": rule.id}),
        ("DELETE FROM forgerange.anchor_rules WHERE id = :id", {"id": rule.id}),
        ("DELETE FROM forgerange.anchor_context_requirements WHERE id = :id", {"id": req.id}),
        (
            "UPDATE forgerange.anchor_context_requirements "
            "SET dreyfus_level = 'expert' WHERE id = :id",
            {"id": req.id},
        ),
    ]:
        err = _rejected(db, sql, **params)
        assert err and "immutable" in err, sql


def test_db_allows_changes_to_unawarded_anchor(db):
    org = make_org(db)
    exp = make_experience(db, org_id=org.id)
    anchor = make_anchor(db, experience_id=exp.id)
    rule = make_anchor_rule(db, anchor_id=anchor.id)
    db.commit()

    assert _rejected(
        db, "UPDATE forgerange.anchors SET name = 'x' WHERE id = :id", id=anchor.id
    ) is None
    assert _rejected(
        db, "DELETE FROM forgerange.anchor_rules WHERE id = :id", id=rule.id
    ) is None
    assert _rejected(
        db, "DELETE FROM forgerange.anchors WHERE id = :id", id=anchor.id
    ) is None


def test_db_allows_only_one_enabled_anchor_per_key(db):
    org = make_org(db)
    exp = make_experience(db, org_id=org.id)
    make_anchor(db, experience_id=exp.id, key="k")
    db.commit()

    err = _rejected(
        db,
        "INSERT INTO forgerange.anchors (experience_id, key, name) "
        "VALUES (:exp, 'k', 'dup')",
        exp=exp.id,
    )
    assert err and "anchors_experience_key_enabled_uidx" in err

    assert _rejected(
        db,
        "INSERT INTO forgerange.anchors (experience_id, key, name, enabled) "
        "VALUES (:exp, 'k', 'retired', false)",
        exp=exp.id,
    ) is None


def test_db_award_survives_attempt_to_remove_its_anchor(db):
    # Before migration 006 the FK was ON DELETE CASCADE and this silently
    # destroyed the award.
    org, exp, anchor, rule, skill, req, participant, award = _awarded_anchor(db)

    _rejected(db, "DELETE FROM forgerange.anchors WHERE id = :id", id=anchor.id)
    db.expire_all()
    assert db.get(AnchorAward, award.id) is not None
