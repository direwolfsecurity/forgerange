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

    Creates AnchorAwardProposal rows.
    Optionally auto-awards anchors (default: True).

    Idempotent by design.
    """
    awarded_anchor_ids: list[UUID] = []

    anchors = _load_anchors(db, evidence)

    for anchor in anchors:
        if _already_awarded(db, anchor.id, evidence.participant_id):
            continue

        rules = _load_rules(db, anchor.id)

        if not _rules_match(rules, evidence):
            continue

        proposal = _create_proposal(db, anchor.id, evidence)

        if auto_award and should_auto_award_anchor(
            anchor_id=anchor.id,
            participant_id=evidence.participant_id,
        ):

            _award_from_proposal(db, proposal)
            awarded_anchor_ids.append(anchor.id)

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


def _already_awarded(
    db: Session,
    anchor_id: UUID,
    participant_id: UUID,
) -> bool:
    return (
        db.execute(
            select(AnchorAward.id)
            .where(AnchorAward.anchor_id == anchor_id)
            .where(AnchorAward.participant_id == participant_id)
        )
        .first()
        is not None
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


def _create_proposal(
    db: Session,
    anchor_id: UUID,
    evidence: EvidenceRecord,
) -> AnchorAwardProposal:
    proposal = AnchorAwardProposal(
        anchor_id=anchor_id,
        participant_id=evidence.participant_id,
        evidence_record_id=evidence.id,
        proposed_at=datetime.now(timezone.utc),
        rationale="Anchor rules satisfied by evidence",
        context_json={
            "verb_iri": evidence.verb_iri,
            "object_iri": evidence.object_iri,
            "target_instance_id": str(evidence.target_instance_id)
            if evidence.target_instance_id
            else None,
        },
    )
    db.add(proposal)
    db.flush()
    return proposal


def _award_from_proposal(
    db: Session,
    proposal: AnchorAwardProposal,
) -> None:
    award = AnchorAward(
        anchor_id=proposal.anchor_id,
        participant_id=proposal.participant_id,
        evidence_record_id=proposal.evidence_record_id,
        awarded_at=datetime.now(timezone.utc),
        created_at=datetime.now(timezone.utc),
        notes="Auto-awarded from proposal",
    )
    db.add(award)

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
