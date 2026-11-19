# app/routes/evidence.py

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import select

from app.db import get_db
from app.core.security import (
    get_current_admin,
    require_roles,
    require_same_org,
)
from app.models.enums import RoleType
from app.schemas.xapi import XAPIStatementIn
from app.schemas.evidence import EvidenceRecordOut

from app.models.participant import Participant
from app.models.target_instance import TargetInstance
from app.models.experience_assignment import ExperienceAssignment
from app.models.evidence_record import EvidenceRecord

from app.services.evidence_ingest import ingest_statement


router = APIRouter(prefix="/api/evidence", tags=["Evidence"])


# ============================================================
# XAPI INGESTION (ADMIN / SERVICE ONLY)
# ============================================================
@router.post("/xapi", response_model=EvidenceRecordOut)
async def ingest_xapi_statement(
    statement: XAPIStatementIn,
    db: Session = Depends(get_db),
    _admin=Depends(get_current_admin),
):
    rec = await ingest_statement(db, statement)
    return EvidenceRecordOut.model_validate(rec, from_attributes=True)


# ============================================================
# READ — BY PARTICIPANT
# ============================================================
@router.get(
    "/participants/{participant_id}",
    response_model=list[EvidenceRecordOut],
)
def list_evidence_for_participant(
    participant_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles(RoleType.admin, RoleType.instructor)),
):
    participant = db.get(Participant, participant_id)
    if not participant:
        return []

    require_same_org(participant.org_id, current_user)

    rows = db.execute(
        select(EvidenceRecord)
        .where(EvidenceRecord.participant_id == participant_id)
        .order_by(EvidenceRecord.statement_timestamp.asc())
    ).scalars().all()

    return [
        EvidenceRecordOut.model_validate(r, from_attributes=True)
        for r in rows
    ]


# ============================================================
# READ — BY EXPERIENCE ASSIGNMENT
# ============================================================
@router.get(
    "/assignments/{experience_assignment_id}",
    response_model=list[EvidenceRecordOut],
)
def list_evidence_for_experience_assignment(
    experience_assignment_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles(RoleType.admin, RoleType.instructor)),
):
    ea = db.get(ExperienceAssignment, experience_assignment_id)
    if not ea:
        return []

    participant = db.get(Participant, ea.participant_id)
    if not participant:
        return []

    require_same_org(participant.org_id, current_user)

    rows = db.execute(
        select(EvidenceRecord)
        .where(EvidenceRecord.experience_assignment_id == experience_assignment_id)
        .order_by(EvidenceRecord.statement_timestamp.asc())
    ).scalars().all()

    return [
        EvidenceRecordOut.model_validate(r, from_attributes=True)
        for r in rows
    ]


# ============================================================
# READ — BY TARGET INSTANCE
# ============================================================
@router.get(
    "/targets/{target_instance_id}",
    response_model=list[EvidenceRecordOut],
)
def list_evidence_for_target_instance(
    target_instance_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles(RoleType.admin, RoleType.instructor)),
):
    ti = db.get(TargetInstance, target_instance_id)
    if not ti:
        return []

    rows = db.execute(
        select(EvidenceRecord)
        .where(EvidenceRecord.target_instance_id == target_instance_id)
        .order_by(EvidenceRecord.statement_timestamp.asc())
    ).scalars().all()

    # Enforce org boundary per row: a target instance can carry evidence from
    # participants across orgs, so filter every row by the caller's org rather
    # than sampling the first one. require_same_org keeps the tenant rule in one
    # place (super_admin sees all; org users see only their own org's rows).
    allowed = []
    for r in rows:
        participant = db.get(Participant, r.participant_id)
        if participant is None:
            continue
        try:
            require_same_org(participant.org_id, current_user)
        except HTTPException:
            continue
        allowed.append(r)

    return [
        EvidenceRecordOut.model_validate(r, from_attributes=True)
        for r in allowed
    ]
