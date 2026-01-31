#/app/schemas/anchor.py

from uuid import UUID
from datetime import datetime
from pydantic import BaseModel


class AnchorOut(BaseModel):
    id: UUID
    experience_id: UUID
    key: str
    name: str
    description: str | None
    enabled: bool
    created_at: datetime

    class Config:
        from_attributes = True
