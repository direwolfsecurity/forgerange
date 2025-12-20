from uuid import UUID
from pydantic import BaseModel


class IndustryBase(BaseModel):
    name: str
    description: str | None = None


class IndustryRead(IndustryBase):
    id: UUID

    class Config:
        orm_mode = True


class TargetIndustryRead(BaseModel):
    id: UUID
    industry: IndustryRead

    class Config:
        orm_mode = True
