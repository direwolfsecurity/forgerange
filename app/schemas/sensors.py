from uuid import UUID
from typing import Any, Dict, Literal, Optional
from pydantic import BaseModel
from datetime import datetime


SensorType = Literal["hypervisor", "network", "host", "ids", "physical", "custom"]
SensorDimensionRole = Literal["primary", "secondary", "augmenting"]


class SensorCreate(BaseModel):
    key: str
    type: SensorType
    display_name: str
    version: Optional[str] = None
    emits_json: Dict[str, Any] = {}
    limitations_json: Dict[str, Any] = {}
    metadata_json: Dict[str, Any] = {}


class SensorUpdate(BaseModel):
    # key intentionally excluded — immutable once created (matches
    # AnchorAuthoringUpdate's exclusion of key/experience_id).
    type: Optional[SensorType] = None
    display_name: Optional[str] = None
    version: Optional[str] = None
    emits_json: Optional[Dict[str, Any]] = None
    limitations_json: Optional[Dict[str, Any]] = None
    metadata_json: Optional[Dict[str, Any]] = None


class SensorDimensionSupportCreate(BaseModel):
    dimension_key: str
    role: SensorDimensionRole
    confidence_ceiling: float
    assumptions_json: Dict[str, Any] = {}


class SensorDimensionSupportOut(SensorDimensionSupportCreate):
    sensor_id: UUID

    class Config:
        from_attributes = True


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
