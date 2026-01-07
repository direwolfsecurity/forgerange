# app/schemas/experiences_validation.py

from __future__ import annotations

from datetime import datetime
from typing import Dict, List
from uuid import UUID

from pydantic import BaseModel


class ExperienceValidationOut(BaseModel):
    experience_id: UUID

    # Whether the experience can enter each lifecycle state
    can_enter: Dict[str, bool]

    # Blocking reasons (prevent transition)
    blocking: List[dict]

    # Non-blocking warnings
    warnings: List[dict]

    # Per-facet status lights (green/yellow/red)
    facet_status: Dict[str, str]

    computed_at: datetime
