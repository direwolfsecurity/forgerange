from uuid import UUID
from datetime import datetime
from typing import Any

from pydantic import BaseModel


# -----------------------------------------
# Canonical Anchor Authoring Schemas (V2)
# -----------------------------------------

class AnchorAuthoringBase(BaseModel):
    experience_id: UUID
    key: str
    name: str
    description: str | None = None

    enabled: bool = True

    framework_id: UUID | None = None
    dimension_key: str | None = None

    assertion_semantics: dict[str, Any] = {}


class AnchorAuthoringCreate(AnchorAuthoringBase):
    pass


class AnchorAuthoringUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    enabled: bool | None = None

    framework_id: UUID | None = None
    dimension_key: str | None = None

    assertion_semantics: dict[str, Any] | None = None


class AnchorAuthoringOut(AnchorAuthoringBase):
    id: UUID
    created_at: datetime

    class Config:
        from_attributes = True
