# app/schemas/provisioning.py

from __future__ import annotations

from typing import List, Optional, Literal
from uuid import UUID
from pydantic import BaseModel

from .target_instance import TargetInstanceOut
from .experience_assignment import ExperienceAssignmentOut


class TargetProvisionConfig(BaseModel):
    """
    One rule for how to create instances from a template.
    """
    template_id: UUID

    # per_participant: one instance per participant_id
    # shared: one instance shared by all participants (participant_id = null)
    mode: Literal["per_participant", "shared"] = "per_participant"

    # Orchestration knobs
    is_persistent: bool = False
    reset_policy: str = "on-experience-end"

    # Optional overrides that are merged into template.default_settings
    metadata_overrides: dict = {}


class ProvisionRequest(BaseModel):
    """
    Request to generate (and optionally apply) a provision plan.
    """
    participant_ids: List[UUID]
    targets: List[TargetProvisionConfig]

    # If true, actually write TargetInstances + ExperienceAssignments to DB.
    # If false, just simulate and return the plan (no DB side-effects).
    apply: bool = False


class ProvisionPlanResult(BaseModel):
    """
    Result of generating a provision plan.
    """
    experience_id: UUID
    applied: bool
    instances: List[TargetInstanceOut]
    assignments: List[ExperienceAssignmentOut]
