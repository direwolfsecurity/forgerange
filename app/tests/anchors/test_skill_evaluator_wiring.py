#/app/tests/anchors/test_skill_evaluator_wiring.py
#
# 0i. The skill evaluator runs whenever an anchor is awarded automatically
# from evidence, not only on the manual POST /api/anchors/award.
#
# A (skill, Dreyfus level) may have a threshold rule, a pattern rule, both,
# or neither (skill_rules is unique on skill, level, rule_type):
#   - neither: the level cannot be earned. No assertion, no error.
#   - both:    every rule must be satisfied.
# A context requirement naming a (skill, level) that has no rule is refused
# when it is authored, because the anchor could never earn it.

from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import text

from app.models.anchor_award import AnchorAward
from app.models.enums import RoleType
from app.models.evidence_record import EvidenceRecord
from app.services import anchor_awarder
from app.services.anchor_awarder import award_anchors_for_evidence
from app.services.skill_evaluator import evaluate_anchor_award_in

from .helpers import (
    make_user,
    make_org,
    make_experience,
    make_anchor,
    make_anchor_rule,
    make_anchor_context_requirement,
    make_award,
    make_skill,
    make_skill_rule,
    make_participant,
)


def _evidence(db, experience_id, participant_id) -> EvidenceRecord:
    now = datetime.now(timezone.utc)
    rec = EvidenceRecord(
        participant_id=participant_id,
        experience_id=experience_id,
        lrs_statement_id=uuid4(),
        verb_iri="urn:verb:x",
        object_iri="urn:obj:x",
        statement_timestamp=now,
        lrs_stored_at=now,
        received_at=now,
        raw_statement={},
        created_at=now,
    )
    db.add(rec)
    db.flush()
    return rec


def _assertions(db, participant_id, skill_id):
    return db.execute(
        text(
            "SELECT dreyfus_level FROM forgerange.skill_assertions "
            "WHERE participant_id = :p AND skill_id = :s"
        ),
        {"p": participant_id, "s": skill_id},
    ).scalars().all()


def _progress(db, participant_id, skill_id):
    return db.execute(
        text(
            "SELECT highest_eligible_level FROM forgerange.skill_progress_state "
            "WHERE participant_id = :p AND skill_id = :s"
        ),
        {"p": participant_id, "s": skill_id},
    ).scalar()


def _setup(db):
    org = make_org(db)
    exp = make_experience(db, org_id=org.id)
    participant = make_participant(db, org_id=org.id)
    skill = make_skill(db)
    anchor = make_anchor(db, experience_id=exp.id)
    # An anchor with no rule matches nothing, so give it one that matches
    # the evidence built by _evidence().
    make_anchor_rule(
        db,
        anchor.id,
        match_verb_iri="urn:verb:x",
        match_object_iri_prefix="urn:obj:",
    )
    make_anchor_context_requirement(db, anchor_id=anchor.id, skill_id=skill.id)
    return org, exp, participant, skill, anchor


# ---------------------------------------------------------------------------
# Automatic awarder -> evaluator
# ---------------------------------------------------------------------------

def test_automatic_award_asserts_the_skill(db):
    _, exp, participant, skill, anchor = _setup(db)
    make_skill_rule(db, skill.id, {})

    awarded = award_anchors_for_evidence(
        db=db, evidence=_evidence(db, exp.id, participant.id)
    )

    assert awarded == [anchor.id]
    assert _assertions(db, participant.id, skill.id) == ["novice"]
    assert _progress(db, participant.id, skill.id) == "novice"


def test_automatic_award_without_a_met_rule_asserts_nothing(db):
    _, exp, participant, skill, anchor = _setup(db)
    make_skill_rule(db, skill.id, {"min_distinct_target_instances": 2})

    awarded = award_anchors_for_evidence(
        db=db, evidence=_evidence(db, exp.id, participant.id)
    )

    assert awarded == [anchor.id]
    assert _assertions(db, participant.id, skill.id) == []


def test_an_evaluator_fault_does_not_lose_the_award(db, monkeypatch):
    _, exp, participant, skill, anchor = _setup(db)
    make_skill_rule(db, skill.id, {})
    evidence = _evidence(db, exp.id, participant.id)
    db.commit()

    def boom(*args, **kwargs):
        raise RuntimeError("evaluator fault")

    monkeypatch.setattr(anchor_awarder, "evaluate_anchor_award_in", boom)

    awarded = award_anchors_for_evidence(db=db, evidence=evidence)

    assert awarded == [anchor.id]


def test_an_anchor_with_no_rules_is_never_awarded(db):
    org = make_org(db)
    exp = make_experience(db, org_id=org.id)
    participant = make_participant(db, org_id=org.id)
    make_anchor(db, experience_id=exp.id)  # no rules

    awarded = award_anchors_for_evidence(
        db=db, evidence=_evidence(db, exp.id, participant.id)
    )

    assert awarded == []


# ---------------------------------------------------------------------------
# Neither rule type / both rule types
# ---------------------------------------------------------------------------

def test_a_level_with_no_rule_cannot_be_earned_and_does_not_raise(db):
    _, _, participant, skill, anchor = _setup(db)
    award = make_award(db, anchor.id, participant.id)

    evaluate_anchor_award_in(db, award.id)

    assert _assertions(db, participant.id, skill.id) == []
    assert _progress(db, participant.id, skill.id) is None


def test_a_level_with_both_rule_types_needs_both(db):
    _, exp, participant, skill, anchor = _setup(db)
    key = f"req-{uuid4().hex[:8]}"
    make_skill_rule(db, skill.id, {}, rule_type="threshold")
    make_skill_rule(db, skill.id, {"required_anchors": [key]}, rule_type="pattern")
    award = make_award(db, anchor.id, participant.id)

    # Threshold met, pattern not.
    evaluate_anchor_award_in(db, award.id)
    assert _assertions(db, participant.id, skill.id) == []

    required = make_anchor(db, experience_id=exp.id, key=key)
    make_award(db, required.id, participant.id)

    evaluate_anchor_award_in(db, award.id)
    assert _assertions(db, participant.id, skill.id) == ["novice"]


# ---------------------------------------------------------------------------
# Authoring
# ---------------------------------------------------------------------------

def _requirement(skill_id, level="novice"):
    return {
        "skill_id": str(skill_id),
        "dreyfus_level": level,
        "min_instruction_scaffolding": "none",
        "min_environment_ambiguity": "low",
    }


def test_context_requirement_for_a_level_with_no_rule_is_refused(auth_as, db, client):
    org = make_org(db)
    exp = make_experience(db, org_id=org.id)
    anchor = make_anchor(db, experience_id=exp.id)
    skill = make_skill(db)
    make_skill_rule(db, skill.id, {}, level="novice")
    db.commit()
    auth_as(make_user(RoleType.admin, org_id=org.id))
    url = f"/api/anchors/{anchor.id}/context-requirements"

    res = client.post(url, json=_requirement(skill.id, "competent"))
    assert res.status_code == 422, res.text
    assert "no rule" in res.json()["detail"]

    res = client.post(url, json=_requirement(skill.id, "novice"))
    assert res.status_code == 201, res.text


def test_context_requirement_for_an_unknown_skill_is_404(auth_as, db, client):
    org = make_org(db)
    exp = make_experience(db, org_id=org.id)
    anchor = make_anchor(db, experience_id=exp.id)
    db.commit()
    auth_as(make_user(RoleType.admin, org_id=org.id))

    res = client.post(
        f"/api/anchors/{anchor.id}/context-requirements",
        json=_requirement(uuid4()),
    )
    assert res.status_code == 404, res.text
