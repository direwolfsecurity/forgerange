from uuid import UUID
from typing import Any, Dict, Optional
from pydantic import BaseModel
from datetime import datetime


class SensorOut(BaseModel):
    id: UUID
    key: str
    type: str
    display_name: str
    version: Optional[str]

    emits_json: Dict[str, Any]
    limitations_json: Dict[str, Any]
    metadata_json: Dict[str, Any]

    created_at: datetime
class SensorDimensionBindingOut(BaseModel):
    dimension_key: str
    role: str
    confidence_ceiling: float
    assumptions_json: dict


class SensorForExperienceOut(BaseModel):
    id: UUID
    key: str
    type: str
    display_name: str
    version: str | None = None
    dimensions: list[SensorDimensionBindingOut]
class SensorsForExperienceResponse(BaseModel):
    experience_id: UUID
    sensors: list[SensorForExperienceOut]
