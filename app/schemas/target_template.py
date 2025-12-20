from __future__ import annotations
from typing import Optional, List
from uuid import UUID
from datetime import datetime
from pydantic import BaseModel


class TargetTemplateBase(BaseModel):
    name: str
    description: Optional[str] = None
    category: str
    base_image_ref: Optional[str] = None
    default_settings: dict = {}

    industry_ids: List[str] = []
    service_ids: List[str] = []
    mitre_technique_ids: List[str] = []


class TargetTemplateCreate(TargetTemplateBase):
    pass


class TargetTemplateUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    category: Optional[str] = None
    base_image_ref: Optional[str] = None
    default_settings: Optional[dict] = None

    industry_ids: Optional[List[str]] = None
    service_ids: Optional[List[str]] = None
    mitre_technique_ids: Optional[List[str]] = None


class TargetTemplateOut(TargetTemplateBase):
    id: UUID
    created_at: datetime

    class Config:
        from_attributes = True
