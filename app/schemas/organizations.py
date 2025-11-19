# app/schemas/organizations.py

from pydantic import BaseModel, Field
from uuid import UUID
from typing import Optional
from datetime import datetime


# ============================================================
# Base shared fields
# ============================================================

class OrgBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = None


# ============================================================
# Create
# ============================================================

class OrgCreate(OrgBase):
    pass


# ============================================================
# Update
# ============================================================

class OrgUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    description: Optional[str] = None


# ============================================================
# Output
# ============================================================

class OrgOut(OrgBase):
    id: UUID
    created_at: datetime

    class Config:
        from_attributes = True
