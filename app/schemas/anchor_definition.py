from uuid import UUID
from datetime import datetime
from pydantic import BaseModel


class AnchorDefinitionBase(BaseModel):
    anchor_id: UUID

    difficulty_level: str | None = None
    skill_domain: str | None = None

    mitre_technique_id: str | None = None
    mitre_tactic_id: str | None = None

    learning_objective: str | None = None
    assessment_notes: str | None = None


class AnchorDefinitionCreate(AnchorDefinitionBase):
    pass


class AnchorDefinitionUpdate(BaseModel):
    difficulty_level: str | None = None
    skill_domain: str | None = None
    mitre_technique_id: str | None = None
    mitre_tactic_id: str | None = None
    learning_objective: str | None = None
    assessment_notes: str | None = None


class AnchorDefinitionOut(AnchorDefinitionBase):
    id: UUID
    created_at: datetime

    class Config:
        from_attributes = True
