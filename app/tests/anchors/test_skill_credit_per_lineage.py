#/app/tests/anchors/test_skill_credit_per_lineage.py
#
# Skill credit is per anchor lineage, not per anchor version (decision
# 2026-11-16). Copying an awarded anchor makes a v2 with the same
# root_anchor_id; a participant may end up with an award row on v1 and
# another on v2. Both rows are kept as evidence, but everything that COUNTS
# awards credits the lineage once, by its earliest award: the v1 award
# stands and cannot be re-earned on v2.

import json
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from sqlalchemy import text

from app.models.anchor import Anchor
from app.models.anchor_award import AnchorAward
from app.models.enums import RoleType
from app.services.skill_evaluator import (
    CREDITED_AWARDS_SQL,
    evaluate_anchor_award_in,
    rebuild_participant_skills_in,
)

from .helpers import (
    make_user,
    make_org,
    make_experience,
    make_anchor,
    make_anchor_context_requirement,
    make_skill,
    make_participant,
)

T0 = datetime(2026, 11, 1, tzinfo=timezone.utc)


def _target_instance(db):
    target_id, instance_id = uuid4(), uuid4()
    db.execute(
        text(
            "INSERT INTO forgerange.targets (id, name, target_type) "
            "VALUES (:id, :name, 'vm')"
        ),
        {"id": target_id, "name": f"t-{target_id.hex[:8]}"},
    )
    db.execute(
        text("INSERT INTO forgerange.target_instances (id, target_id) VALUES (:id, :t)"),
        {"id": instance_id, "t": target_id},
    )
    return instance_id


def _evidence(db, experience_id, participant_id, target_instance_id=None):
    evidence_id = uuid4()
    db.execute(
        text(
            """
            INSERT INTO forgerange.evidence_records
                (id, participant_id, experience_id, target_instance_id,
                 lrs_statement_id, verb_iri, object_iri, statement_timestamp,
                 lrs_stored_at, raw_statement)
            VALUES (:id, :p, :exp, :ti, :stmt, 'urn:verb:x', 'urn:obj:x',
                    now(), now(), CAST(:raw AS jsonb))
            """
        ),
        {
            "id": evidence_id,
            "p": participant_id,
            "exp": experience_id,
            "ti": target_instance_id,
            "stmt": uuid4(),
            "raw": json.dumps({}),
        },
    )
    return evidence_id


def _award(db, anchor, participant, days=0, evidence_record_id=None):
    award = AnchorAward(
        anchor_id=anchor.id,
        participant_id=participant.id,
        evidence_record_id=evidence_record_id,
        awarded_at=T0 + timedelta(days=days),
    )
    db.add(award)
    db.flush()
    return award


def _copy(db, original, **overrides):
    """What POST /api/anchors/{id}/copy does to the anchor rows."""
    original.enabled = False
    db.flush()
    copy = Anchor(
        experience_id=original.experience_id,
        key=overrides.get("key", original.key),
        name=original.name,
        source_anchor_id=original.id,
        version=original.version + 1,
    )
    db.add(copy)
    db.flush()
    return copy


def _skill_rule(db, skill_id, definition, level="novice", rule_type="threshold"):
    db.execute(
        text(
            """
            INSERT INTO forgerange.skill_rules
                (skill_id, dreyfus_level, rule_type, rule_definition)
            VALUES (:s, :lvl, :rt, CAST(:rd AS jsonb))
            """
        ),
        {"s": skill_id, "lvl": level, "rt": rule_type, "rd": json.dumps(definition)},
    )


def _assertions(db, participant_id, skill_id):
    return db.execute(
        text(
            "SELECT dreyfus_level FROM forgerange.skill_assertions "
            "WHERE participant_id = :p AND skill_id = :s"
        ),
        {"p": participant_id, "s": skill_id},
    ).scalars().all()


def _credited(db, participant_id):
    return db.execute(
        text(CREDITED_AWARDS_SQL), {"pid": participant_id}
    ).mappings().all()


# ---------------------------------------------------------------------------
# Lineage root (set by the database)
# ---------------------------------------------------------------------------

def test_root_is_self_for_an_original_and_inherited_down_the_chain(db):
    exp = make_experience(db, org_id=make_org(db).id)
    v1 = make_anchor(db, experience_id=exp.id, key="scan")
    v2 = _copy(db, v1)
    v3 = _copy(db, v2)
    other = make_anchor(db, experience_id=exp.id, key="other")

    assert v1.root_anchor_id == v1.id
    assert v2.root_anchor_id == v1.id
    assert v3.root_anchor_id == v1.id
    assert other.root_anchor_id == other.id


def test_copy_endpoint_keeps_the_root(auth_as, db, client):
    org = make_org(db)
    exp = make_experience(db, org_id=org.id)
    v1 = make_anchor(db, experience_id=exp.id, key="scan")
    db.commit()
    auth_as(make_user(RoleType.admin, org_id=org.id))

    res = client.post(f"/api/anchors/{v1.id}/copy")
    assert res.status_code == 201, res.text
    assert db.get(Anchor, res.json()["id"]).root_anchor_id == v1.id


# ---------------------------------------------------------------------------
# Credited awards
# ---------------------------------------------------------------------------

def test_awards_on_two_versions_are_one_credit_and_the_first_stands(db):
    org = make_org(db)
    exp = make_experience(db, org_id=org.id)
    participant = make_participant(db, org_id=org.id)
    v1 = make_anchor(db, experience_id=exp.id, key="scan")
    first = _award(db, v1, participant, days=0)
    v2 = _copy(db, v1)
    second = _award(db, v2, participant, days=5)

    # Both rows are kept as evidence.
    kept = db.execute(
        text("SELECT id FROM forgerange.anchor_awards WHERE participant_id = :p"),
        {"p": participant.id},
    ).scalars().all()
    assert set(kept) == {first.id, second.id}

    credited = _credited(db, participant.id)
    assert [c["id"] for c in credited] == [first.id]
    assert credited[0]["anchor_id"] == v1.id


def test_grouping_is_by_root_not_by_key(db):
    org = make_org(db)
    exp = make_experience(db, org_id=org.id)
    participant = make_participant(db, org_id=org.id)

    # Same lineage under a different key: still one credit.
    v1 = make_anchor(db, experience_id=exp.id, key="scan")
    _award(db, v1, participant, days=0)
    v2 = _copy(db, v1, key="scan-renamed")
    _award(db, v2, participant, days=1)

    # An unrelated anchor that reuses a retired key: a separate credit.
    v2.enabled = False
    db.flush()
    unrelated = make_anchor(db, experience_id=exp.id, key="scan")
    _award(db, unrelated, participant, days=2)

    credited = _credited(db, participant.id)
    assert {c["anchor_id"] for c in credited} == {v1.id, unrelated.id}


def test_other_participants_are_not_affected(db):
    org = make_org(db)
    exp = make_experience(db, org_id=org.id)
    early, late = make_participant(db, org_id=org.id), make_participant(db, org_id=org.id)
    v1 = make_anchor(db, experience_id=exp.id, key="scan")
    _award(db, v1, early)
    v2 = _copy(db, v1)
    only = _award(db, v2, late, days=3)

    # Someone who first earned it on v2 is credited on v2.
    assert [c["id"] for c in _credited(db, late.id)] == [only.id]


# ---------------------------------------------------------------------------
# Evaluator
# ---------------------------------------------------------------------------

def test_threshold_does_not_count_a_re_earned_version_as_a_second_target(db):
    org = make_org(db)
    exp = make_experience(db, org_id=org.id)
    participant = make_participant(db, org_id=org.id)
    skill = make_skill(db)
    _skill_rule(db, skill.id, {"min_distinct_target_instances": 2})

    v1 = make_anchor(db, experience_id=exp.id, key="scan")
    make_anchor_context_requirement(db, anchor_id=v1.id, skill_id=skill.id)
    a1 = _award(
        db, v1, participant, days=0,
        evidence_record_id=_evidence(db, exp.id, participant.id, _target_instance(db)),
    )
    v2 = _copy(db, v1)
    make_anchor_context_requirement(db, anchor_id=v2.id, skill_id=skill.id)
    a2 = _award(
        db, v2, participant, days=1,
        evidence_record_id=_evidence(db, exp.id, participant.id, _target_instance(db)),
    )

    # Two award rows on two target instances, but one anchor: 1 < 2.
    evaluate_anchor_award_in(db, a1.id)
    evaluate_anchor_award_in(db, a2.id)
    rebuild_participant_skills_in(db, participant.id)
    assert _assertions(db, participant.id, skill.id) == []

    # A genuinely different anchor on another target instance reaches 2.
    other = make_anchor(db, experience_id=exp.id, key="other")
    make_anchor_context_requirement(db, anchor_id=other.id, skill_id=skill.id)
    a3 = _award(
        db, other, participant, days=2,
        evidence_record_id=_evidence(db, exp.id, participant.id, _target_instance(db)),
    )
    evaluate_anchor_award_in(db, a3.id)
    assert _assertions(db, participant.id, skill.id) == ["novice"]


def test_a_later_version_cannot_earn_a_skill_the_first_award_did_not(db):
    org = make_org(db)
    exp = make_experience(db, org_id=org.id)
    participant = make_participant(db, org_id=org.id)
    old_skill, new_skill = make_skill(db), make_skill(db)
    _skill_rule(db, old_skill.id, {})
    _skill_rule(db, new_skill.id, {})

    v1 = make_anchor(db, experience_id=exp.id, key="scan")
    make_anchor_context_requirement(db, anchor_id=v1.id, skill_id=old_skill.id)
    a1 = _award(db, v1, participant, days=0)

    # v2 is edited to feed a different skill, then earned by the same person.
    v2 = _copy(db, v1)
    make_anchor_context_requirement(db, anchor_id=v2.id, skill_id=new_skill.id)
    a2 = _award(db, v2, participant, days=1)

    evaluate_anchor_award_in(db, a2.id)
    rebuild_participant_skills_in(db, participant.id)

    assert _assertions(db, participant.id, old_skill.id) == ["novice"]
    assert _assertions(db, participant.id, new_skill.id) == []

    # Someone new, earning it on v2 first, gets what v2 says.
    newcomer = make_participant(db, org_id=org.id)
    a3 = _award(db, v2, newcomer, days=2)
    evaluate_anchor_award_in(db, a3.id)
    assert _assertions(db, newcomer.id, new_skill.id) == ["novice"]
    assert _assertions(db, newcomer.id, old_skill.id) == []


def test_required_anchor_is_satisfied_by_an_award_on_a_retired_version(db):
    org = make_org(db)
    exp = make_experience(db, org_id=org.id)
    participant = make_participant(db, org_id=org.id)
    skill = make_skill(db)
    key = f"req-{uuid4().hex[:8]}"
    _skill_rule(db, skill.id, {"required_anchors": [key]}, rule_type="pattern")

    v1 = make_anchor(db, experience_id=exp.id, key=key)
    make_anchor_context_requirement(db, anchor_id=v1.id, skill_id=skill.id)
    a1 = _award(db, v1, participant)
    _copy(db, v1)

    evaluate_anchor_award_in(db, a1.id)
    assert _assertions(db, participant.id, skill.id) == ["novice"]


# ---------------------------------------------------------------------------
# Read-side counts
# ---------------------------------------------------------------------------

def test_progress_summary_counts_a_lineage_once(auth_as, db, client):
    org = make_org(db)
    exp = make_experience(db, org_id=org.id)
    participant = make_participant(db, org_id=org.id)
    v1 = make_anchor(db, experience_id=exp.id, key="scan")
    make_anchor(db, experience_id=exp.id, key="other")
    _award(db, v1, participant, days=0)
    v2 = _copy(db, v1)
    _award(db, v2, participant, days=1)
    db.commit()
    auth_as(make_user(RoleType.admin, org_id=org.id))

    res = client.get(
        f"/api/anchors/experiences/{exp.id}/participants/{participant.id}/summary"
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["total_anchors"] == 2
    assert body["enabled_anchors"] == 2
    assert body["awarded_anchors"] == 1
    assert body["completion_percent"] == 50.0


def test_anchor_progress_shows_a_v1_award_against_the_current_version(
    auth_as, db, client
):
    org = make_org(db)
    exp = make_experience(db, org_id=org.id)
    participant = make_participant(db, org_id=org.id)
    v1 = make_anchor(db, experience_id=exp.id, key="scan")
    make_anchor(db, experience_id=exp.id, key="other")
    _award(db, v1, participant, days=0)
    v2 = _copy(db, v1)
    db.commit()
    auth_as(make_user(RoleType.admin, org_id=org.id))
    url = f"/api/read/experiences/{exp.id}/participants/{participant.id}/anchors"

    rows = {r["anchor_key"]: r for r in client.get(url).json()}
    assert set(rows) == {"scan", "other"}
    assert rows["scan"]["anchor_id"] == str(v2.id)
    assert rows["scan"]["awarded"] is True
    assert rows["other"]["awarded"] is False
    first_awarded_at = rows["scan"]["awarded_at"]

    # Earning it again on v2 adds no row and does not move the date.
    _award(db, v2, participant, days=4)
    db.commit()
    res = client.get(url).json()
    assert len(res) == 2
    scan = next(r for r in res if r["anchor_key"] == "scan")
    assert scan["awarded_at"] == first_awarded_at


def test_progress_state_is_the_highest_level_by_dreyfus_order(db):
    org = make_org(db)
    exp = make_experience(db, org_id=org.id)
    participant = make_participant(db, org_id=org.id)
    skill = make_skill(db)
    _skill_rule(db, skill.id, {})
    anchor = make_anchor(db, experience_id=exp.id)
    make_anchor_context_requirement(db, anchor_id=anchor.id, skill_id=skill.id)
    award = _award(db, anchor, participant)

    def state():
        return db.execute(
            text(
                "SELECT highest_eligible_level FROM forgerange.skill_progress_state "
                "WHERE participant_id = :p AND skill_id = :s"
            ),
            {"p": participant.id, "s": skill.id},
        ).scalar()

    evaluate_anchor_award_in(db, award.id)
    assert state() == "novice"

    # "expert" sorts before "novice" alphabetically; it must still win.
    db.execute(
        text(
            "INSERT INTO forgerange.skill_assertions "
            "(participant_id, skill_id, dreyfus_level, basis) "
            "VALUES (:p, :s, 'expert', 'test')"
        ),
        {"p": participant.id, "s": skill.id},
    )
    evaluate_anchor_award_in(db, award.id)
    assert state() == "expert"
