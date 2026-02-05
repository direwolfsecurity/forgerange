# app/schemas/dimensions.py

from typing import Any, Dict, List
from uuid import UUID

from pydantic import BaseModel


# ---------------------------------------------------------------------
# Global Dimension (read-only inventory)
# ---------------------------------------------------------------------

class DimensionOut(BaseModel):
    key: str
    name: str
    description: str
    metadata_json: Dict[str, Any]


# ---------------------------------------------------------------------
# Dimension declared by an Experience
# ---------------------------------------------------------------------

class ExperienceDimensionOut(BaseModel):
    dimension_key: str


class ExperienceDimensionsResponse(BaseModel):
    experience_id: UUID
    dimensions: List[DimensionOut]
