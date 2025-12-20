from uuid import UUID
from pydantic import BaseModel


class MITRERowRead(BaseModel):
    id: UUID
    tactic_id: str
    technique_id: str
    subtechnique_id: str | None = None
    notes: str | None = None

    class Config:
        orm_mode = True
