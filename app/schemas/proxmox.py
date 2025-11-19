from uuid import UUID
from datetime import datetime
from typing import Optional
from pydantic import BaseModel, IPvAnyAddress, AnyHttpUrl


class ProxmoxNodeBase(BaseModel):
    name: Optional[str] = None
    ip_address: IPvAnyAddress
    api_url: AnyHttpUrl
    username: str


class ProxmoxNodeCreate(ProxmoxNodeBase):
    password: str


class ProxmoxNodeUpdate(BaseModel):
    name: Optional[str] = None
    ip_address: Optional[IPvAnyAddress] = None
    api_url: Optional[AnyHttpUrl] = None
    username: Optional[str] = None
    password: Optional[str] = None
    status: Optional[str] = None


class ProxmoxNodeOut(ProxmoxNodeBase):
    id: UUID
    status: Optional[str] = None
    last_checked: Optional[datetime] = None
    created_at: datetime

    class Config:
        from_attributes = True
