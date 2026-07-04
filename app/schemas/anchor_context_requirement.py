# app/schemas/anchor_context_requirement.py

from uuid import UUID
from datetime import datetime

from pydantic import BaseModel


# -----------------------------------------
# Anchor Context Requirement Schemas (Authoring, V2)
# -----------------------------------------
# Add + delete only, same precedent as anchor rules — a context requirement
# is a simple declarative constraint row, corrected by delete + recreate.

class AnchorContextRequirementCreate(BaseModel):
    skill_id: UUID
    dreyfus_level: str
    min_instruction_scaffolding: str
    min_environment_ambiguity: str


class AnchorContextRequirementOut(AnchorContextRequirementCreate):
    id: UUID
    anchor_id: UUID
    created_at: datetime

    class Config:
        from_attributes = True
