# app/routes/experiences.py

from __future__ import annotations

from typing import List, Optional
from uuid import UUID
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.db import get_db
from app.core.security import get_current_admin

from app.models.experience import Experience
from app.models.experience_assignment import ExperienceAssignment
from app.models.participant import Participant
from app.models.target_template import TargetTemplate
from app.models.target_instance import TargetInstance

from app.schemas.experience import (
    ExperienceCreate,
    ExperienceUpdate,
    ExperienceOut,
)
from app.schemas.experience_assignment import (
    ExperienceAssignmentOut,
)
from app.schemas.target_instance import TargetInstanceOut
from app.schemas.provisioning import (
    ProvisionRequest,
    ProvisionPlanResult,
)

from pydantic import BaseModel


router = APIRouter(
    prefix="/api/experiences",
    tags=["experiences"],
    dependencies=[Depends(get_current_admin)],
)

# ============================================================
# Experience CRUD
# ============================================================

@router.get("/", response_model=List[ExperienceOut])
def list_experiences(
    db: Session = Depends(get_db),
    mode: Optional[str] = Query(None),
):
    query = db.query(Experience)
    if mode is not None:
        query = query.filter(Experience.mode == mode)
    return query.order_by(Experience.created_at.desc()).all()


@router.post("/", response_model=ExperienceOut, status_code=status.HTTP_201_CREATED)
def create_experience(payload: ExperienceCreate, db: Session = Depends(get_db)):
    exp = Experience(
        name=payload.name,
        description=payload.description,
        mode=payload.mode,
        start_time=payload.start_time,
        end_time=payload.end_time,
    )
    db.add(exp)
    db.commit()
    db.refresh(exp)
    return exp


@router.get("/{experience_id}", response_model=ExperienceOut)
def get_experience(experience_id: UUID, db: Session = Depends(get_db)):
    exp = db.query(Experience).filter(Experience.id == experience_id).first()
    if not exp:
        raise HTTPException(status_code=404, detail="Experience not found")
    return exp


@router.put("/{experience_id}", response_model=ExperienceOut)
def update_experience(
    experience_id: UUID,
    payload: ExperienceUpdate,
    db: Session = Depends(get_db),
):
    exp = db.query(Experience).filter(Experience.id == experience_id).first()
    if not exp:
        raise HTTPException(status_code=404, detail="Experience not found")

    data = payload.model_dump(exclude_unset=True)
    for field, value in data.items():
        setattr(exp, field, value)

    db.commit()
    db.refresh(exp)
    return exp


@router.delete("/{experience_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_experience(experience_id: UUID, db: Session = Depends(get_db)):
    exp = db.query(Experience).filter(Experience.id == experience_id).first()
    if not exp:
        raise HTTPException(status_code=404, detail="Experience not found")
    db.delete(exp)
    db.commit()
    return None


# ============================================================
# Assignments — List + Bulk Create
# ============================================================

@router.get("/{experience_id}/assignments", response_model=List[ExperienceAssignmentOut])
def list_experience_assignments(experience_id: UUID, db: Session = Depends(get_db)):
    return (
        db.query(ExperienceAssignment)
        .filter(ExperienceAssignment.experience_id == experience_id)
        .order_by(ExperienceAssignment.created_at.asc())
        .all()
    )


class BulkAssignmentItem(BaseModel):
    participant_id: UUID
    target_instance_id: UUID
    permission: str = "owner"


class BulkAssignmentRequest(BaseModel):
    assignments: List[BulkAssignmentItem]


@router.post(
    "/{experience_id}/assignments/bulk",
    response_model=List[ExperienceAssignmentOut],
    status_code=status.HTTP_201_CREATED,
)
def bulk_assign_targets_to_participants(
    experience_id: UUID,
    payload: BulkAssignmentRequest,
    db: Session = Depends(get_db),
):
    exp = db.query(Experience).filter(Experience.id == experience_id).first()
    if not exp:
        raise HTTPException(status_code=404, detail="Experience not found")

    created: list[ExperienceAssignment] = []

    for item in payload.assignments:
        participant = db.query(Participant).filter(Participant.id == item.participant_id).first()
        if not participant:
            raise HTTPException(
                status_code=400,
                detail=f"Participant {item.participant_id} not found",
            )

        ti = db.query(TargetInstance).filter(TargetInstance.id == item.target_instance_id).first()
        if not ti:
            raise HTTPException(
                status_code=400,
                detail=f"TargetInstance {item.target_instance_id} not found",
            )

        ea = ExperienceAssignment(
            experience_id=experience_id,
            participant_id=item.participant_id,
            target_instance_id=item.target_instance_id,
            permission=item.permission,
        )
        db.add(ea)
        created.append(ea)

    db.commit()
    for ea in created:
        db.refresh(ea)

    return created


# ============================================================
# Provision Plan Generator (Preview + Apply)
# ============================================================

@router.post(
    "/{experience_id}/provision-plan",
    response_model=ProvisionPlanResult,
)
def generate_or_apply_provision_plan(
    experience_id: UUID,
    payload: ProvisionRequest,
    db: Session = Depends(get_db),
):
    exp = db.query(Experience).filter(Experience.id == experience_id).first()
    if not exp:
        raise HTTPException(status_code=404, detail="Experience not found")

    if not payload.participant_ids:
        raise HTTPException(status_code=400, detail="participant_ids cannot be empty")

    # Load participants
    participants = (
        db.query(Participant)
        .filter(Participant.id.in_(payload.participant_ids))
        .all()
    )
    participant_by_id = {p.id: p for p in participants}

    missing_pids = [pid for pid in payload.participant_ids if pid not in participant_by_id]
    if missing_pids:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown participant_ids: {', '.join(str(x) for x in missing_pids)}",
        )

    # Load templates
    template_ids = {cfg.template_id for cfg in payload.targets}
    templates = (
        db.query(TargetTemplate)
        .filter(TargetTemplate.id.in_(template_ids))
        .all()
    )
    template_by_id = {t.id: t for t in templates}

    missing_templates = [tid for tid in template_ids if tid not in template_by_id]
    if missing_templates:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown template_ids: {', '.join(str(x) for x in missing_templates)}",
        )

    created_instances: List[TargetInstance] = []
    created_assignments: List[ExperienceAssignment] = []

    def merge_settings(template: TargetTemplate, overrides: dict) -> dict:
        base = dict(template.default_settings or {})
        base.update(overrides or {})
        return base

    # =====================
    # APPLY MODE
    # =====================
    if payload.apply:
        for cfg in payload.targets:
            template = template_by_id[cfg.template_id]

            if cfg.mode == "per_participant":
                for pid in payload.participant_ids:
                    inst = TargetInstance(
                        template_id=template.id,
                        experience_id=experience_id,
                        participant_id=pid,
                        state="pending",
                        is_persistent=cfg.is_persistent,
                        reset_policy=cfg.reset_policy,
                        metadata_json=merge_settings(template, cfg.metadata_overrides),
                    )
                    db.add(inst)
                    created_instances.append(inst)

            elif cfg.mode == "shared":
                inst = TargetInstance(
                    template_id=template.id,
                    experience_id=experience_id,
                    participant_id=None,
                    state="pending",
                    is_persistent=cfg.is_persistent,
                    reset_policy=cfg.reset_policy,
                    metadata_json=merge_settings(template, cfg.metadata_overrides),
                )
                db.add(inst)
                created_instances.append(inst)

            else:
                raise HTTPException(status_code=400, detail=f"Unsupported mode: {cfg.mode}")

        # Flush to assign IDs
        db.flush()

        # Assignments
        for inst in created_instances:
            if inst.participant_id is not None:
                target_pids = [inst.participant_id]
            else:
                target_pids = payload.participant_ids

            for pid in target_pids:
                ea = ExperienceAssignment(
                    experience_id=experience_id,
                    participant_id=pid,
                    target_instance_id=inst.id,
                    permission="owner",
                )
                db.add(ea)
                created_assignments.append(ea)

        db.commit()

        # Refresh output
        for inst in created_instances:
            db.refresh(inst)
        for ea in created_assignments:
            db.refresh(ea)

        instances_out = [
            TargetInstanceOut.model_validate(inst, from_attributes=True)
            for inst in created_instances
        ]
        assignments_out = [
            ExperienceAssignmentOut.model_validate(ea, from_attributes=True)
            for ea in created_assignments
        ]

        return ProvisionPlanResult(
            experience_id=experience_id,
            applied=True,
            instances=instances_out,
            assignments=assignments_out,
        )

    # =====================
    # PREVIEW (apply == False)
    # =====================

    import uuid as uuidlib
    now = datetime.utcnow()

    instances_out: List[TargetInstanceOut] = []
    assignments_out: List[ExperienceAssignmentOut] = []

    for cfg in payload.targets:
        template = template_by_id[cfg.template_id]

        if cfg.mode == "per_participant":
            for pid in payload.participant_ids:
                inst_id = uuidlib.uuid4()
                instances_out.append(
                    TargetInstanceOut(
                        id=inst_id,
                        template_id=template.id,
                        experience_id=experience_id,
                        participant_id=pid,
                        ip_address=None,
                        hostname=None,
                        infra_ref=None,
                        state="pending",
                        is_persistent=cfg.is_persistent,
                        reset_policy=cfg.reset_policy,
                        metadata_json=merge_settings(template, cfg.metadata_overrides),
                        created_at=now,
                        destroyed_at=None,
                    )
                )

        elif cfg.mode == "shared":
            inst_id = uuidlib.uuid4()
            instances_out.append(
                TargetInstanceOut(
                    id=inst_id,
                    template_id=template.id,
                    experience_id=experience_id,
                    participant_id=None,
                    ip_address=None,
                    hostname=None,
                    infra_ref=None,
                    state="pending",
                    is_persistent=cfg.is_persistent,
                    reset_policy=cfg.reset_policy,
                    metadata_json=merge_settings(template, cfg.metadata_overrides),
                    created_at=now,
                    destroyed_at=None,
                )
            )

    # Preview assignments
    for inst in instances_out:
        if inst.participant_id:
            pids = [inst.participant_id]
        else:
            pids = payload.participant_ids

        for pid in pids:
            assignments_out.append(
                ExperienceAssignmentOut(
                    id=uuidlib.uuid4(),
                    experience_id=experience_id,
                    participant_id=pid,
                    target_instance_id=inst.id,
                    permission="owner",
                    created_at=now,
                )
            )

    return ProvisionPlanResult(
        experience_id=experience_id,
        applied=False,
        instances=instances_out,
        assignments=assignments_out,
    )
