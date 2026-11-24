import logging
from uuid import UUID
from datetime import datetime, timezone
from typing import List

from sqlalchemy.orm import Session
from sqlalchemy import select

from app.models.anchor import Anchor
from app.models.anchor_rule import AnchorRule
from app.models.anchor_award import AnchorAward
from app.models.anchor_award_proposal import AnchorAwardProposal
from app.models.evidence_record import EvidenceRecord
from app.services.anchor_play import holds_award
from app.services.session_framing import framing_for_award, session_id_from_statement
from app.services.skill_evaluator import evaluate_anchor_award_in

log = logging.getLogger(__name__)


# ---------------------------------------------------------
# Public API
# ---------------------------------------------------------

def award_anchors_for_evidence(
    *,
    db: Session,
    evidence: EvidenceRecord,
    auto_award: bool = True,
) -> list[UUID]:
    """
    Evaluate anchor rules for a newly created EvidenceRecord.

    Awards matching anchors (default) and records one AnchorAwardProposal
    audit row for the evidence record.

    Idempotent by design.
    """
    awarded_anchor_ids: list[UUID] = []
    matched_anchor_ids: list[UUID] = []

    anchors = _load_anchors(db, evidence)

    for anchor in anchors:
        if holds_award(db, anchor.id, evidence.participant_id):
            continue

        rules = _load_rules(db, anchor.id)

        if not _rules_match(rules, evidence):
            continue

        matched_anchor_ids.append(anchor.id)

        if auto_award and should_auto_award_anchor(
            anchor_id=anchor.id,
            participant_id=evidence.participant_id,
        ):
            award = _award(db, anchor.id, evidence)
            awarded_anchor_ids.append(anchor.id)
            _evaluate_skills(db, award)

    if awarded_anchor_ids:
        # One audit row per evidence record (anchor_award_proposals has one
        # row per evidence record: the candidates and what was resolved).
        db.add(
            AnchorAwardProposal(
                evidence_record_id=evidence.id,
                participant_id=evidence.participant_id,
                candidate_anchor_ids=matched_anchor_ids,
                resolution="auto_awarded",
                resolved_anchor_id=awarded_anchor_ids[0],
            )
        )

    if awarded_anchor_ids:
        db.commit()

    return awarded_anchor_ids


# ---------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------

def _load_anchors(db: Session, evidence: EvidenceRecord) -> list[Anchor]:
    return (
        db.execute(
            select(Anchor)
            .where(Anchor.experience_id == evidence.experience_id)
            .where(Anchor.enabled.is_(True))
        )
        .scalars()
        .all()
    )


def _load_rules(db: Session, anchor_id: UUID) -> list[AnchorRule]:
    return (
        db.execute(
            select(AnchorRule).where(AnchorRule.anchor_id == anchor_id)
        )
        .scalars()
        .all()
    )


def _rules_match(
    rules: list[AnchorRule],
    evidence: EvidenceRecord,
) -> bool:
    # An anchor with no rules matches nothing. (It used to match every
    # statement, so a rule-less anchor was awarded by the first piece of
    # evidence in its experience.)
    if not rules:
        return False

    for rule in rules:
        if rule.match_verb_iri and rule.match_verb_iri != evidence.verb_iri:
            return False

        if rule.match_object_iri_prefix and not evidence.object_iri.startswith(
            rule.match_object_iri_prefix
        ):
            return False

        if rule.require_target_instance_id:
            if not evidence.target_instance_id:
                return False
            if rule.target_instance_id != evidence.target_instance_id:
                return False

    return True


def _evaluate_skills(db: Session, award: AnchorAward) -> None:
    """
    Run the skill evaluator for a fresh award. A fault here must never lose
    the award, so it runs in a savepoint and is logged, not raised; the
    evaluator is idempotent and rebuild_participant_skills can replay it.
    """
    try:
        with db.begin_nested():
            evaluate_anchor_award_in(db, award.id)
    except Exception:
        log.exception("skill evaluation failed for award %s", award.id)


def _award(
    db: Session,
    anchor_id: UUID,
    evidence: EvidenceRecord,
) -> AnchorAward:
    award = AnchorAward(
        anchor_id=anchor_id,
        participant_id=evidence.participant_id,
        evidence_record_id=evidence.id,
        awarded_at=datetime.now(timezone.utc),
        created_at=datetime.now(timezone.utc),
        notes="Auto-awarded from evidence",
        # Freeze how it was earned: the framing of the session this evidence
        # belongs to (None for a session with no framing, which earns novice).
        context_json=framing_for_award(
            db,
            participant_id=evidence.participant_id,
            experience_id=evidence.experience_id,
            at=evidence.statement_timestamp,
            session_id=session_id_from_statement(evidence.raw_statement),
        ),
    )
    db.add(award)
    db.flush()
    return award


def should_auto_award_anchor(
    *,
    anchor_id: UUID,
    participant_id: UUID,
) -> bool:
    """
    Policy hook.
    For now: always auto-award.
    Later: instructor rules, org policy, red/blue mode, etc.
    """
    return True
