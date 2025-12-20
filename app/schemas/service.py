from uuid import UUID
from pydantic import BaseModel


class ServiceBase(BaseModel):
    name: str
    protocol: str
    default_port: int | None = None
    description: str | None = None


class ServiceRead(ServiceBase):
    id: UUID

    class Config:
        orm_mode = True


class TargetServiceRead(BaseModel):
    id: UUID
    port: int | None = None
    metadata_json: dict | None = None
    service: ServiceRead

    class Config:
        orm_mode = True
