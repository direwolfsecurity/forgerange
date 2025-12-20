from uuid import UUID
from pydantic import BaseModel


class CVEBase(BaseModel):
    cve_id: str
    cvss_score: float | None = None
    cvss_vector: str | None = None
    summary: str | None = None


class CVERead(CVEBase):
    id: UUID
    source_json: dict | None = None

    class Config:
        orm_mode = True


class TargetCVERead(BaseModel):
    id: UUID
    notes: str | None = None
    cve: CVERead

    class Config:
        orm_mode = True
