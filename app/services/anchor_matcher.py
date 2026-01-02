# app/services/anchor_matcher.py

from __future__ import annotations

from uuid import UUID
from typing import List, Dict, Any

from sqlalchemy import text
from sqlalchemy.orm import Session


def find_candidate_anchors_for_evidence(
    db: Session,
    *,
    evidence_record_id: UUID,
) -> Dict[str, Any]:
    """
    Pure matcher.
    Given an evidence record, return candidate anchors that match anchor_rules.

    NO side effects.
    NO evaluator calls.
    """

    evidence = db.execute(
        text("""
            SELECT
                id,
                participant_id,
                experience_id,
                verb_iri,
                object_iri,
                target_instance_id
            FROM evidence_records
            WHERE id = :id
        """),
        {"id": evidence_record_id},
    ).mappings().one_or_none()

    if not evidence:
        return {
            "evidence_id": evidence_record_id,
            "participant_id": None,
            "candidate_anchor_ids": [],
            "matched_rules": [],
        }

    rules = db.execute(
        text("""
            SELECT
                ar.id              AS rule_id,
                ar.anchor_id       AS anchor_id,
                ar.match_verb_iri,
                ar.match_object_iri_prefix,
                ar.target_instance_id,
                ar.require_target_instance_id
            FROM anchor_rules ar
            JOIN anchors a ON a.id = ar.anchor_id
            WHERE a.experience_id = :experience_id
              AND a.enabled = TRUE
        """),
        {"experience_id": evidence["experience_id"]},
    ).mappings().all()

    matched_rules: List[Dict[str, Any]] = []

    for rule in rules:
        # ---- verb match ----
        if rule["match_verb_iri"]:
            if rule["match_verb_iri"] != evidence["verb_iri"]:
                continue

        # ---- object prefix match ----
        if rule["match_object_iri_prefix"]:
            if not evidence["object_iri"].startswith(
                rule["match_object_iri_prefix"]
            ):
                continue

        # ---- target instance match ----
        if rule["require_target_instance_id"]:
            if not evidence["target_instance_id"]:
                continue
            if rule["target_instance_id"] != evidence["target_instance_id"]:
                continue

        matched_rules.append(
            {
                "rule_id": rule["rule_id"],
                "anchor_id": rule["anchor_id"],
            }
        )

    candidate_anchor_ids = sorted(
        {r["anchor_id"] for r in matched_rules}
    )

    return {
        "evidence_id": evidence["id"],
        "participant_id": evidence["participant_id"],
        "candidate_anchor_ids": candidate_anchor_ids,
        "matched_rules": matched_rules,
    }
