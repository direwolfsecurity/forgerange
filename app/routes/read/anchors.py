# app/routes/read/anchors.py
"""
ANCHOR LENS — READ / RUNTIME VIEW

This module provides a *lens* over anchor truth.
It MUST NOT:
- define anchor semantics
- mutate anchor meaning
- introduce new anchor fields

All anchor truth lives in:
- app/models/anchor.py
- app/routes/anchor_definitions.py
"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import text
from uuid import UUID

from app.db import get_db
from app.core.security import require_roles, require_same_org
from app.models.enums import RoleType
from app.models.experience import Experience
from app.models.anchor import Anchor
from app.models.anchor_award import AnchorAward
from app.schemas.read.anchors import (
    AnchorProgressOut,
    AnchorTraceRowOut,
    ExperienceStateOut,
)

router = APIRouter(prefix="/api/read", tags=["read"])


@router.get(
    "/experiences/{experience_id}/participants/{participant_id}/anchors",
    response_model=list[AnchorProgressOut],
)
def get_anchor_progress(
    experience_id: UUID,
    participant_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles(RoleType.admin, RoleType.instructor)),
):
    experience = db.get(Experience, experience_id)
    if experience is None:
        raise HTTPException(status_code=404, detail="Experience not found")
    require_same_org(experience.org_id, current_user)

    query = text("""
        SELECT
            a.id                         AS anchor_id,
            a.key                        AS anchor_key,
            a.name                       AS anchor_name,
            a.description                AS anchor_description,

            (aa.id IS NOT NULL)          AS awarded,
            aa.awarded_at                AS awarded_at,

            aa.evidence_record_id        AS evidence_record_id,
            er.statement_timestamp       AS evidence_statement_timestamp,

            COUNT(ar.id)                 AS rule_count

        FROM anchors a

        -- The participant's award for this anchor's lineage: the earliest
        -- one on any version. An award earned on a retired version stands
        -- for the version that replaced it, and is never shown twice.
        LEFT JOIN LATERAL (
            SELECT x.id, x.awarded_at, x.evidence_record_id
            FROM anchor_awards x
            JOIN anchors v
              ON v.id = x.anchor_id
            WHERE v.root_anchor_id = a.root_anchor_id
              AND x.participant_id = :participant_id
            ORDER BY x.awarded_at ASC, x.id ASC
            LIMIT 1
        ) aa ON TRUE

        LEFT JOIN evidence_records er
            ON er.id = aa.evidence_record_id

        LEFT JOIN anchor_rules ar
            ON ar.anchor_id = a.id

        WHERE a.experience_id = :experience_id
          AND a.enabled = TRUE

        GROUP BY
            a.id,
            a.key,
            a.name,
            a.description,
            aa.id,
            aa.awarded_at,
            aa.evidence_record_id,
            er.statement_timestamp

        ORDER BY a.created_at ASC;
    """)

    return db.execute(
        query,
        {
            "experience_id": experience_id,
            "participant_id": participant_id,
        },
    ).mappings().all()


@router.get(
    "/anchor-awards/{anchor_award_id}/trace",
    response_model=list[AnchorTraceRowOut],
)
def get_anchor_trace(
    anchor_award_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles(RoleType.admin, RoleType.instructor)),
):
    award = db.get(AnchorAward, anchor_award_id)
    if award is None:
        raise HTTPException(status_code=404, detail="Anchor award not found")
    anchor = db.get(Anchor, award.anchor_id)
    experience = db.get(Experience, anchor.experience_id) if anchor else None
    if experience is None:
        raise HTTPException(status_code=404, detail="Experience not found")
    require_same_org(experience.org_id, current_user)

    query = text("""
        SELECT
            aa.id                     AS anchor_award_id,
            aa.awarded_at,

            a.id                      AS anchor_id,
            a.key                     AS anchor_key,
            a.name                    AS anchor_name,

            er.id                     AS evidence_record_id,
            er.verb_iri,
            er.object_iri,
            er.statement_timestamp,
            er.target_instance_id,

            ar.id                     AS rule_id,
            ar.match_verb_iri,
            ar.match_object_iri_prefix,
            ar.target_instance_id     AS rule_target_instance_id,
            ar.require_target_instance_id

        FROM anchor_awards aa

        JOIN anchors a
            ON a.id = aa.anchor_id

        LEFT JOIN evidence_records er
            ON er.id = aa.evidence_record_id

        LEFT JOIN anchor_rules ar
            ON ar.anchor_id = a.id

        WHERE aa.id = :anchor_award_id
        ORDER BY ar.created_at ASC;
    """)

    return db.execute(
        query,
        {"anchor_award_id": anchor_award_id},
    ).mappings().all()


@router.get(
    "/experiences/{experience_id}/participants/{participant_id}/state",
    response_model=ExperienceStateOut,
)
def get_experience_state(
    experience_id: UUID,
    participant_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles(RoleType.admin, RoleType.instructor)),
):
    experience = db.get(Experience, experience_id)
    if experience is None:
        raise HTTPException(status_code=404, detail="Experience not found")
    require_same_org(experience.org_id, current_user)

    query = text("""
        SELECT
            CASE
                WHEN NOT EXISTS (
                    SELECT 1
                    FROM evidence_records er
                    WHERE er.experience_id = :experience_id
                      AND er.participant_id = :participant_id
                )
                THEN 'not_started'

                WHEN EXISTS (
                    SELECT 1
                    FROM anchor_awards aa
                    JOIN anchors a
                      ON a.id = aa.anchor_id
                    WHERE a.experience_id = :experience_id
                      AND a.key = 'completion'
                      AND aa.participant_id = :participant_id
                )
                THEN 'completed'

                ELSE 'in_progress'
            END AS experience_state;
    """)

    return db.execute(
        query,
        {
            "experience_id": experience_id,
            "participant_id": participant_id,
        },
    ).mappings().one()
