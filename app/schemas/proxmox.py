from uuid import UUID
from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field, IPvAnyAddress, AnyHttpUrl


class ProxmoxNodeBase(BaseModel):
    name: Optional[str] = None
    ip_address: IPvAnyAddress
    api_url: AnyHttpUrl
    username: str


class ProxmoxNodeCreate(ProxmoxNodeBase):
    password: str
    max_concurrent_sessions: int = Field(6, ge=1, le=200)


class ProxmoxNodeUpdate(BaseModel):
    name: Optional[str] = None
    ip_address: Optional[IPvAnyAddress] = None
    api_url: Optional[AnyHttpUrl] = None
    username: Optional[str] = None
    password: Optional[str] = None
    status: Optional[str] = None
    max_concurrent_sessions: Optional[int] = Field(None, ge=1, le=200)


class ProxmoxNodeOut(ProxmoxNodeBase):
    id: UUID
    status: Optional[str] = None
    max_concurrent_sessions: int = 6
    last_checked: Optional[datetime] = None
    # Pinned certificate fingerprint; None means connections are unverified.
    tls_fingerprint: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True
