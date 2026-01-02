# app/services/skill_evaluator.py

from __future__ import annotations

from uuid import UUID
from typing import Dict, Any, Iterable, List

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db import SessionLocal


DREYFUS_ORDER: List[str] = [
    "novice",
    "advanced_beginner",
    "competent",
    "proficient",
    "expert",
]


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
        award = _load_anchor_award(db, anchor_award_id)
        if not award:
            return

        _evaluate_for_participant(
            db,
            participant_id=award["participant_id"],
            anchor_id=award["anchor_id"],
            context={},  # context added in later steps
        )
    finally:
        db.close()


def rebuild_participant_skills(participant_id: UUID) -> None:
    """
    Replay all anchor awards for a participant and rebuild eligibility state.
    Deterministic and idempotent.
    """
    db = SessionLocal()
    try:
        awards = db.execute(
            text("""
                SELECT id, anchor_id
                FROM anchor_awards
                WHERE participant_id = :pid
                ORDER BY awarded_at ASC
            """),
            {"pid": participant_id},
        ).mappings().all()

        for award in awards:
            _evaluate_for_participant(
                db,
                participant_id=participant_id,
                anchor_id=award["anchor_id"],
                context={},  # context added in later steps
            )
    finally:
        db.close()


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
    Without explicit context, eligibility collapses to novice.
    """

    instruction = context.get("instruction_scaffolding_level")
    environment = context.get("environment_ambiguity_level")

    if not instruction or not environment:
        return ["novice"]

    rows = db.execute(
        text("""
            SELECT dreyfus_level
            FROM anchor_context_requirements
            WHERE skill_id = :skill_id
              AND anchor_id = :anchor_id
              AND min_instruction_scaffolding <= :instruction
              AND min_environment_ambiguity <= :environment
        """),
        {
            "skill_id": skill_id,
            "anchor_id": anchor_id,
            "instruction": instruction,
            "environment": environment,
        },
    ).mappings().all()

    levels = {r["dreyfus_level"] for r in rows}
    return [lvl for lvl in DREYFUS_ORDER if lvl in levels]


def _rules_satisfied(
    db: Session,
    *,
    participant_id: UUID,
    skill_id: UUID,
    dreyfus_level: str,
) -> bool:

    rule = db.execute(
        text("""
            SELECT rule_definition
            FROM skill_rules
            WHERE skill_id = :skill_id
              AND dreyfus_level = :level
        """),
        {"skill_id": skill_id, "level": dreyfus_level},
    ).mappings().one()

    rd = rule["rule_definition"] or {}

    # Threshold: distinct targets
    if "min_distinct_target_instances" in rd:
        count = db.execute(
            text("""
                SELECT COUNT(DISTINCT aa.target_instance_id)
                FROM anchor_awards aa
                JOIN anchor_context_requirements acr
                  ON acr.anchor_id = aa.anchor_id
                WHERE aa.participant_id = :pid
                  AND acr.skill_id = :skill_id
            """),
            {"pid": participant_id, "skill_id": skill_id},
        ).scalar()

        if count < rd["min_distinct_target_instances"]:
            return False

    # Pattern: required anchors
    if "required_anchors" in rd:
        required = set(rd["required_anchors"])

        rows = db.execute(
            text("""
                SELECT a.key
                FROM anchor_awards aa
                JOIN anchors a ON a.id = aa.anchor_id
                WHERE aa.participant_id = :pid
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

    db.commit()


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
                MAX(dreyfus_level)
            FROM skill_assertions
            WHERE participant_id = :pid
              AND skill_id = :sid
            ON CONFLICT (participant_id, skill_id)
            DO UPDATE SET
                highest_eligible_level = EXCLUDED.highest_eligible_level,
                last_evaluated_at = now()
        """),
        {"pid": participant_id, "sid": skill_id},
    )

    db.commit()
