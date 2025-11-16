from uuid import UUID
from datetime import datetime
from pydantic import BaseModel


class TeamBase(BaseModel):
    name: str
    org: str | None = None


class TeamCreate(TeamBase):
    pass


class TeamUpdate(BaseModel):
    name: str | None = None
    org: str | None = None


class TeamOut(TeamBase):
    id: UUID
    created_at: datetime

    class Config:
        from_attributes = True
