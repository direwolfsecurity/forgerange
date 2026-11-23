# Evaluator governance harness (was scripts/assert_step13b_evaluator.py, which
# read whatever participant the live DB happened to hold). Builds its own
# rows inside the rolled-back db fixture, so it needs no seed data.
#
# Asserts: a rebuild with no awards asserts nothing; the evaluator is
# idempotent; a rebuild after the fact does not duplicate assertions.

from sqlalchemy import text

from app.services.skill_evaluator import (
    evaluate_anchor_award_in,
    rebuild_participant_skills_in,
)

from .helpers import (
    make_anchor,
    make_anchor_context_requirement,
    make_award,
    make_experience,
    make_org,
    make_participant,
    make_skill,
    make_skill_rule,
)


def _count(db, participant_id):
    return db.execute(
        text(
            "SELECT COUNT(*) FROM forgerange.skill_assertions"
            " WHERE participant_id = :p"
        ),
        {"p": participant_id},
    ).scalar_one()


def _setup(db):
    org = make_org(db)
    exp = make_experience(db, org_id=org.id)
    anchor = make_anchor(db, exp.id)
    skill = make_skill(db)
    make_skill_rule(db, skill.id, {"min_anchors": 1}, level="novice")
    make_anchor_context_requirement(db, anchor.id, skill.id, "novice")
    participant = make_participant(db, org_id=org.id)
    return anchor, participant


def test_rebuild_without_awards_asserts_nothing(db):
    _, participant = _setup(db)
    before = _count(db, participant.id)
    rebuild_participant_skills_in(db, participant.id)
    assert _count(db, participant.id) == before == 0


def test_evaluator_is_idempotent(db):
    anchor, participant = _setup(db)
    award = make_award(db, anchor.id, participant.id)

    evaluate_anchor_award_in(db, award.id)
    first = _count(db, participant.id)
    evaluate_anchor_award_in(db, award.id)
    second = _count(db, participant.id)

    assert first == second


def test_rebuild_after_evaluation_does_not_duplicate(db):
    anchor, participant = _setup(db)
    award = make_award(db, anchor.id, participant.id)

    evaluate_anchor_award_in(db, award.id)
    first = _count(db, participant.id)
    rebuild_participant_skills_in(db, participant.id)

    assert _count(db, participant.id) == first
