# app/schemas/anchor_rules.py

from uuid import UUID
from datetime import datetime

from pydantic import BaseModel


# -----------------------------------------
# Anchor Rule Schemas (Authoring, V2)
# -----------------------------------------

class AnchorRuleCreate(BaseModel):
    match_verb_iri: str | None = None
    match_object_iri_prefix: str | None = None
    target_instance_id: UUID | None = None
    require_target_instance_id: bool = False


class AnchorRuleOut(AnchorRuleCreate):
    id: UUID
    anchor_id: UUID
    created_at: datetime

    class Config:
        from_attributes = True
