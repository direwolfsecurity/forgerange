# app/routes/evidence.py

from __future__ import annotations

import os
from datetime import datetime, timezone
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
from app.models.experience import Experience
from app.models.target_instance import TargetInstance
from app.models.experience_assignment import ExperienceAssignment
from app.models.evidence_record import EvidenceRecord

from app.services.lrs_client import LRSClient, LRSConfig
from app.services.anchor_awarder import award_anchors_for_evidence


router = APIRouter(prefix="/api/evidence", tags=["Evidence"])


EXT_EXPERIENCE = "https://forgerange.local/extensions/experience_id"
EXT_TARGET_INSTANCE = "https://forgerange.local/extensions/target_instance_id"
EXT_EXPERIENCE_ASSIGNMENT = "https://forgerange.local/extensions/experience_assignment_id"
EXT_SOURCE = "https://forgerange.local/extensions/source"


def _get_required_extension(statement: XAPIStatementIn, key: str) -> str:
    exts = (
        statement.context.extensions
        if statement.context and statement.context.extensions
        else {}
    ) or {}
    val = exts.get(key)
    if not val:
        raise HTTPException(
            status_code=400,
            detail=f"Missing required context extension: {key}",
        )
    return str(val)


# ============================================================
# XAPI INGESTION (ADMIN / SERVICE ONLY)
# ============================================================
@router.post("/xapi", response_model=EvidenceRecordOut)
async def ingest_xapi_statement(
    statement: XAPIStatementIn,
    db: Session = Depends(get_db),
    _admin=Depends(get_current_admin),
):
    # 1) Extract canonical UUIDs (NO invention)
    participant_id = UUID(statement.actor.account.name)
    experience_id = UUID(_get_required_extension(statement, EXT_EXPERIENCE))

    exts = (
        statement.context.extensions
        if statement.context and statement.context.extensions
        else {}
    ) or {}

    target_instance_id = (
        UUID(str(exts[EXT_TARGET_INSTANCE]))
        if exts.get(EXT_TARGET_INSTANCE)
        else None
    )

    experience_assignment_id = (
        UUID(str(exts[EXT_EXPERIENCE_ASSIGNMENT]))
        if exts.get(EXT_EXPERIENCE_ASSIGNMENT)
        else None
    )

    source = str(exts.get(EXT_SOURCE) or "forgerange")

    # 2) Existence checks (schema-first, evidence-first)
    if not db.execute(
        select(Participant.id).where(Participant.id == participant_id)
    ).first():
        raise HTTPException(
            status_code=400,
            detail="Unknown participant_id (not from Step 10)",
        )

    if not db.execute(
        select(Experience.id).where(Experience.id == experience_id)
    ).first():
        raise HTTPException(
            status_code=400,
            detail="Unknown experience_id (not from Step 10)",
        )

    if target_instance_id and not db.execute(
        select(TargetInstance.id).where(TargetInstance.id == target_instance_id)
    ).first():
        raise HTTPException(
            status_code=400,
            detail="Unknown target_instance_id (not from Step 10)",
        )

    if experience_assignment_id and not db.execute(
        select(ExperienceAssignment.id)
        .where(ExperienceAssignment.id == experience_assignment_id)
    ).first():
        raise HTTPException(
            status_code=400,
            detail="Unknown experience_assignment_id (not from Step 10)",
        )

    # 3) Forward verbatim to LRS
    lrs_base = os.getenv("FORGERANGE_LRS_BASE_URL")
    lrs_username = os.getenv("FORGERANGE_LRS_USERNAME")
    lrs_password = os.getenv("FORGERANGE_LRS_PASSWORD")

    if not lrs_base:
        raise HTTPException(
            status_code=500,
            detail="LRS base URL not configured",
        )

    if not lrs_username or not lrs_password:
        raise HTTPException(
            status_code=500,
            detail="LRS credentials not configured",
        )

    lrs = LRSClient(
        LRSConfig(
            base_url=lrs_base,
            username=lrs_username,
            password=lrs_password,
        )
    )

    try:
        lrs_statement_id_str = await lrs.post_statement(
            statement.model_dump(exclude_none=True)
        )
        lrs_statement_id = UUID(lrs_statement_id_str)
    except ValueError:
        raise HTTPException(
            status_code=502,
            detail=f"LRS returned non-UUID statement id: {lrs_statement_id_str}",
        )
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))

    # 4) Timestamps
    if statement.timestamp:
        st = datetime.fromisoformat(statement.timestamp.replace("Z", "+00:00"))
        statement_dt = st.astimezone(timezone.utc)
    else:
        statement_dt = datetime.now(timezone.utc)

    lrs_stored_at = datetime.now(timezone.utc)

    # 5) Idempotent insert
    existing = db.execute(
        select(EvidenceRecord)
        .where(EvidenceRecord.lrs_statement_id == lrs_statement_id)
    ).scalar_one_or_none()

    if existing:
        return EvidenceRecordOut.model_validate(existing, from_attributes=True)

    rec = EvidenceRecord(
        participant_id=participant_id,
        experience_id=experience_id,
        target_instance_id=target_instance_id,
        experience_assignment_id=experience_assignment_id,
        lrs_statement_id=lrs_statement_id,
        verb_iri=statement.verb.id,
        object_iri=statement.object.id,
        statement_timestamp=statement_dt,
        lrs_stored_at=lrs_stored_at,
        received_at=datetime.now(timezone.utc),
        raw_statement=statement.model_dump(),
        source=source,
        created_at=datetime.now(timezone.utc),
    )

    db.add(rec)
    db.commit()
    db.refresh(rec)

    # deterministic side-effect
    award_anchors_for_evidence(db=db, evidence=rec)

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
