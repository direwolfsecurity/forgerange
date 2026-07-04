from __future__ import annotations
from uuid import UUID
from datetime import datetime

from pydantic import BaseModel


class SkillProgressOut(BaseModel):
    skill_id: UUID
    highest_eligible_level: str
    last_evaluated_at: datetime | None

    class Config:
        from_attributes = True


class SkillCatalogOut(BaseModel):
    id: UUID
    key: str
    name: str
    description: str | None
    framework: str
    domain: str
    technique_id: str

    class Config:
        from_attributes = True
