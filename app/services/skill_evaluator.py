# app/services/skill_evaluator.py

from __future__ import annotations

from uuid import UUID
from typing import Dict, Any, Iterable, List

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db import SessionLocal
from app.services.session_framing import eligible_levels


DREYFUS_ORDER: List[str] = [
    "novice",
    "advanced_beginner",
    "competent",
    "proficient",
    "expert",
]


# One credit per anchor lineage.
#
# An anchor with awards is immutable; editing it makes a copy (v2) that
# shares the original's root_anchor_id. A participant can therefore hold an
# award on v1 and another on v2 of what is, for skill purposes, the same
# anchor. Both rows stay in anchor_awards as evidence. For counting, only the
# earliest award per (participant, root) is credited: the v1 award stands and
# the same anchor cannot be re-earned on a later version.
#
# Every query in this module that counts awards reads them through this.
# Requires :pid.
CREDITED_AWARDS_SQL = """
    SELECT DISTINCT ON (a.root_anchor_id)
           aa.id,
           aa.anchor_id,
           aa.evidence_record_id,
           aa.awarded_at,
           aa.context_json,
           a.root_anchor_id,
           a.key AS anchor_key
    FROM anchor_awards aa
    JOIN anchors a ON a.id = aa.anchor_id
    WHERE aa.participant_id = :pid
    ORDER BY a.root_anchor_id, aa.awarded_at ASC, aa.id ASC
"""


# =========================================================
# Public API
# =========================================================

def evaluate_anchor_award(anchor_award_id: UUID) -> None:
    """
    Evaluate skill eligibility resulting from a single anchor award.
    Safe to call multiple times.
    """
    db = SessionLocal()
    try:
        evaluate_anchor_award_in(db, anchor_award_id)
        db.commit()
    finally:
        db.close()


def rebuild_participant_skills(participant_id: UUID) -> None:
    """
    Replay all anchor awards for a participant and rebuild eligibility state.
    Deterministic and idempotent.
    """
    db = SessionLocal()
    try:
        rebuild_participant_skills_in(db, participant_id)
        db.commit()
    finally:
        db.close()


def evaluate_anchor_award_in(db: Session, anchor_award_id: UUID) -> None:
    """evaluate_anchor_award on a caller-supplied session. Does not commit:
    the caller owns the transaction (the awarder runs this in a savepoint)."""
    award = _load_anchor_award(db, anchor_award_id)
    if not award:
        return

    # Evaluate against the credited award of this award's lineage, which may
    # be an earlier one on a previous version. A later-version award thus
    # grants nothing its lineage had not already earned.
    credited = db.execute(
        text(f"""
            WITH credited AS ({CREDITED_AWARDS_SQL})
            SELECT c.anchor_id, c.context_json
            FROM credited c
            JOIN anchors this ON this.root_anchor_id = c.root_anchor_id
            WHERE this.id = :anchor_id
        """),
        {"pid": award["participant_id"], "anchor_id": award["anchor_id"]},
    ).mappings().one()

    _evaluate_for_participant(
        db,
        participant_id=award["participant_id"],
        anchor_id=credited["anchor_id"],
        # The framing frozen onto the credited award when it was earned.
        context=credited["context_json"] or {},
    )


def rebuild_participant_skills_in(db: Session, participant_id: UUID) -> None:
    """rebuild_participant_skills on a caller-supplied session."""
    awards = db.execute(
        text(f"""
            WITH credited AS ({CREDITED_AWARDS_SQL})
            SELECT id, anchor_id, context_json
            FROM credited
            ORDER BY awarded_at ASC, id ASC
        """),
        {"pid": participant_id},
    ).mappings().all()

    for award in awards:
        _evaluate_for_participant(
            db,
            participant_id=participant_id,
            anchor_id=award["anchor_id"],
            context=award["context_json"] or {},
        )


# =========================================================
# Core evaluation logic
# =========================================================

def _evaluate_for_participant(
    db: Session,
    *,
    participant_id: UUID,
    anchor_id: UUID,
    context: Dict[str, Any],
) -> None:
    skill_ids = _skills_for_anchor(db, anchor_id)

    for skill_id in skill_ids:
        eligible_levels = _context_eligible_levels(
            db,
            skill_id=skill_id,
            anchor_id=anchor_id,
            context=context,
        )

        for level in eligible_levels:
            if _rules_satisfied(
                db,
                participant_id=participant_id,
                skill_id=skill_id,
                dreyfus_level=level,
            ):
                _assert_skill_eligibility(
                    db,
                    participant_id=participant_id,
                    skill_id=skill_id,
                    dreyfus_level=level,
                )

        _update_progress_state(
            db,
            participant_id=participant_id,
            skill_id=skill_id,
        )


# =========================================================
# Queries
# =========================================================

def _load_anchor_award(db: Session, anchor_award_id: UUID):
    return db.execute(
        text("""
            SELECT participant_id, anchor_id
            FROM anchor_awards
            WHERE id = :id
        """),
        {"id": anchor_award_id},
    ).mappings().one_or_none()


def _skills_for_anchor(db: Session, anchor_id: UUID) -> Iterable[UUID]:
    rows = db.execute(
        text("""
            SELECT DISTINCT skill_id
            FROM anchor_context_requirements
            WHERE anchor_id = :anchor_id
        """),
        {"anchor_id": anchor_id},
    ).mappings().all()

    return [r["skill_id"] for r in rows]


def _context_eligible_levels(
    db: Session,
    *,
    skill_id: UUID,
    anchor_id: UUID,
    context: Dict[str, Any],
) -> List[str]:
    """
    The skill levels this award can earn, from the level the session was played
    at (frozen onto the award as context["level"]): the levels the anchor
    declares for the skill that are at or below it, by rank. See
    session_framing.eligible_levels.

    Without a recorded framing, eligibility collapses to novice, as before.
    """
    played = context.get("level")
    if played not in DREYFUS_ORDER:
        return eligible_levels(None, set())

    rows = db.execute(
        text("""
            SELECT dreyfus_level
            FROM anchor_context_requirements
            WHERE skill_id = :skill_id
              AND anchor_id = :anchor_id
        """),
        {"skill_id": skill_id, "anchor_id": anchor_id},
    ).mappings().all()

    return eligible_levels(played, {r["dreyfus_level"] for r in rows})


def _rules_satisfied(
    db: Session,
    *,
    participant_id: UUID,
    skill_id: UUID,
    dreyfus_level: str,
) -> bool:
    """
    A (skill, level) may carry a threshold rule, a pattern rule, both, or
    neither (skill_rules is unique on skill, level, rule_type).

    - neither: the level cannot be earned. Not satisfied.
    - both:    every rule must be satisfied.

    rule_type is a label; what is checked is decided by the keys present in
    rule_definition. An empty definition is satisfied by the award itself.
    """
    rules = db.execute(
        text("""
            SELECT rule_definition
            FROM skill_rules
            WHERE skill_id = :skill_id
              AND dreyfus_level = :level
        """),
        {"skill_id": skill_id, "level": dreyfus_level},
    ).mappings().all()

    if not rules:
        return False

    return all(
        _definition_satisfied(
            db,
            participant_id=participant_id,
            skill_id=skill_id,
            rd=rule["rule_definition"] or {},
        )
        for rule in rules
    )


def _definition_satisfied(
    db: Session,
    *,
    participant_id: UUID,
    skill_id: UUID,
    rd: Dict[str, Any],
) -> bool:

    # Threshold: distinct targets. The target instance comes from the
    # evidence record behind the award (anchor_awards has no such column).
    if "min_distinct_target_instances" in rd:
        count = db.execute(
            text(f"""
                WITH credited AS ({CREDITED_AWARDS_SQL})
                SELECT COUNT(DISTINCT er.target_instance_id)
                FROM credited c
                JOIN evidence_records er
                  ON er.id = c.evidence_record_id
                WHERE EXISTS (
                    SELECT 1
                    FROM anchor_context_requirements acr
                    WHERE acr.anchor_id = c.anchor_id
                      AND acr.skill_id = :skill_id
                )
            """),
            {"pid": participant_id, "skill_id": skill_id},
        ).scalar()

        if count < rd["min_distinct_target_instances"]:
            return False

    # Pattern: required anchors
    if "required_anchors" in rd:
        required = set(rd["required_anchors"])

        rows = db.execute(
            text(f"""
                WITH credited AS ({CREDITED_AWARDS_SQL})
                SELECT anchor_key FROM credited
            """),
            {"pid": participant_id},
        ).all()

        present = {r[0] for r in rows}
        if not required.issubset(present):
            return False

    # Contextual transfer (future)
    if rd.get("requires_contextual_transfer"):
        pass

    return True


def _assert_skill_eligibility(
    db: Session,
    *,
    participant_id: UUID,
    skill_id: UUID,
    dreyfus_level: str,
) -> None:

    db.execute(
        text("""
            INSERT INTO skill_assertions (
                participant_id,
                skill_id,
                dreyfus_level,
                basis
            )
            VALUES (:pid, :sid, :level, 'anchor_context_evaluation')
            ON CONFLICT DO NOTHING
        """),
        {
            "pid": participant_id,
            "sid": skill_id,
            "level": dreyfus_level,
        },
    )


def _update_progress_state(
    db: Session,
    *,
    participant_id: UUID,
    skill_id: UUID,
) -> None:

    db.execute(
        text("""
            INSERT INTO skill_progress_state (
                participant_id,
                skill_id,
                highest_eligible_level
            )
            SELECT
                :pid,
                :sid,
                -- Highest by Dreyfus order, not alphabetically.
                (CAST(:levels AS text[]))[
                    MAX(array_position(CAST(:levels AS text[]), dreyfus_level))
                ]
            FROM skill_assertions
            WHERE participant_id = :pid
              AND skill_id = :sid
            -- No assertion yet (rules not met): record nothing.
            HAVING COUNT(*) > 0
            ON CONFLICT (participant_id, skill_id)
            DO UPDATE SET
                highest_eligible_level = EXCLUDED.highest_eligible_level,
                last_evaluated_at = now()
        """),
        {"pid": participant_id, "sid": skill_id, "levels": DREYFUS_ORDER},
    )
