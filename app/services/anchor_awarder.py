# app/services/anchor_awarder.py

from uuid import UUID
from datetime import datetime, timezone

from sqlalchemy.orm import Session
from sqlalchemy import select

from app.models.anchor import Anchor
from app.models.anchor_rule import AnchorRule
from app.models.anchor_award import AnchorAward
from app.models.evidence_record import EvidenceRecord


def award_anchors_for_evidence(
    *,
    db: Session,
    evidence: EvidenceRecord,
) -> list[UUID]:
    """
    Evaluate anchor rules for a newly created EvidenceRecord.
    Returns list of anchor_ids that were awarded.
    Idempotent by design.
    """
    awarded_anchor_ids: list[UUID] = []

    # 1) Load anchors for the same experience
    anchors = db.execute(
        select(Anchor)
        .where(Anchor.experience_id == evidence.experience_id)
        .where(Anchor.enabled.is_(True))
    ).scalars().all()

    for anchor in anchors:
        # Skip if already awarded
        already = db.execute(
            select(AnchorAward.id)
            .where(AnchorAward.anchor_id == anchor.id)
            .where(AnchorAward.participant_id == evidence.participant_id)
        ).first()

        if already:
            continue

        # Load rules
        rules = db.execute(
            select(AnchorRule)
            .where(AnchorRule.anchor_id == anchor.id)
        ).scalars().all()

        # Evaluate rules (ALL must match)
        matched = True
        for rule in rules:
            if rule.match_verb_iri and rule.match_verb_iri != evidence.verb_iri:
                matched = False
                break

            if rule.match_object_iri_prefix and not evidence.object_iri.startswith(rule.match_object_iri_prefix):
                matched = False
                break

            if rule.require_target_instance_id:
                if not evidence.target_instance_id:
                    matched = False
                    break
                if rule.target_instance_id != evidence.target_instance_id:
                    matched = False
                    break

        if not matched:
            continue

        # Award anchor
        award = AnchorAward(
            anchor_id=anchor.id,
            participant_id=evidence.participant_id,
            evidence_record_id=evidence.id,
            awarded_at=datetime.now(timezone.utc),
            created_at=datetime.now(timezone.utc),
        )

        db.add(award)
        awarded_anchor_ids.append(anchor.id)

    # Commit once
    if awarded_anchor_ids:
        db.commit()

    return awarded_anchor_ids
