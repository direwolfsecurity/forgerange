from uuid import UUID
from pydantic import BaseModel


class ICSMetadataRead(BaseModel):
    id: UUID
    ics_type: str
    address: str | None = None
    unit_id: int | None = None
    register: int | None = None
    data_type: str | None = None
    metadata_json: dict | None = None

    class Config:
        orm_mode = True
