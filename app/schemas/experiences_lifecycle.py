# app/schemas/experiences_lifecycle.py
from __future__ import annotations

from enum import Enum
from typing import Optional, Literal
from uuid import UUID
from datetime import datetime

from pydantic import BaseModel, Field


class ExperienceLifecycleState(str, Enum):
    draft = "draft"
    measurable = "measurable"
    publishable = "publishable"
    operational = "operational"
    archived = "archived"
class ExperienceLifecycleTransitionCommand(BaseModel):
    to_state: ExperienceLifecycleState
    reason: Optional[str] = Field(default=None, max_length=2000)

    # Idempotency key (recommended)
    request_id: Optional[UUID] = None

    # Optimistic concurrency (recommended)
    expected_from_state: Optional[ExperienceLifecycleState] = None

    # If true, include validation snapshot in response
    include_validation: bool = False


class ExperienceLifecycleTransitionOut(BaseModel):
    experience_id: UUID
    transition_id: UUID
    from_state: ExperienceLifecycleState
    to_state: ExperienceLifecycleState

    actor_user_id: UUID
    actor_org_id: UUID

    reason: Optional[str] = None
    request_id: Optional[UUID] = None
    occurred_at: datetime

    # Validation payload uses your existing read-side shape
    # Keep it typed if you already have a schema for it; otherwise Any/dict for now.
    validation: Optional[dict] = None


class ExperienceLifecycleOut(BaseModel):
    experience_id: UUID
    current_state: ExperienceLifecycleState
    updated_at: datetime


class ExperienceLifecycleTransitionsOut(BaseModel):
    experience_id: UUID
    transitions: list[ExperienceLifecycleTransitionOut]
