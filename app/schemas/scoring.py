from uuid import UUID
from pydantic import BaseModel


class TargetScoringRead(BaseModel):
    id: UUID

    enabled: bool
    base_points: int
    first_blood_bonus: int

    flag_regex: str | None = None
    dynamic_flag_url: str | None = None

    metadata_json: dict | None = None

    class Config:
        orm_mode = True
