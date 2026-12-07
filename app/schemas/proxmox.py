from uuid import UUID
from datetime import datetime
from typing import Optional
from typing import Literal
from pydantic import BaseModel, Field, IPvAnyAddress, AnyHttpUrl, model_validator

# What a Proxmox server is for (migration 027).
NodeRole = Literal["practice", "infrastructure", "red", "blue"]


class ProxmoxNodeBase(BaseModel):
    name: Optional[str] = None
    ip_address: IPvAnyAddress
    api_url: AnyHttpUrl
    username: str


class PracticeSettings(BaseModel):
    """Practice labs (migration 025). A practice server is made by range
    assets/white/practice-proxmox/setup.sh: its username is then the API
    token id (forgerange@pve!practice) and its password the token secret."""

    practice_labs: bool = False
    practice_pool: str = Field("practice", pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{0,39}$")
    practice_bridge_first: int = Field(1001, ge=1, le=9999)
    practice_bridge_count: int = Field(20, ge=1, le=99)
    practice_max_labs: int = Field(7, ge=0, le=99)
    practice_max_starting: int = Field(2, ge=1, le=20)

    @model_validator(mode="after")
    def _bridges_fit(self):
        if self.practice_bridge_first + self.practice_bridge_count > 10000:
            raise ValueError("practice bridges must stay below vmbr10000")
        return self


class ProxmoxNodeCreate(ProxmoxNodeBase, PracticeSettings):
    password: str
    # Omitted by older clients: then practice_labs decides.
    role: Optional[NodeRole] = None
    max_concurrent_sessions: int = Field(6, ge=1, le=200)


class ProxmoxNodeUpdate(BaseModel):
    name: Optional[str] = None
    ip_address: Optional[IPvAnyAddress] = None
    api_url: Optional[AnyHttpUrl] = None
    username: Optional[str] = None
    password: Optional[str] = None
    status: Optional[str] = None
    max_concurrent_sessions: Optional[int] = Field(None, ge=1, le=200)
    role: Optional[NodeRole] = None
    practice_labs: Optional[bool] = None
    practice_pool: Optional[str] = Field(None, pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{0,39}$")
    practice_bridge_first: Optional[int] = Field(None, ge=1, le=9999)
    practice_bridge_count: Optional[int] = Field(None, ge=1, le=99)
    practice_max_labs: Optional[int] = Field(None, ge=0, le=99)
    practice_max_starting: Optional[int] = Field(None, ge=1, le=20)


class ProxmoxNodeOut(ProxmoxNodeBase, PracticeSettings):
    id: UUID
    role: NodeRole = "infrastructure"
    status: Optional[str] = None
    max_concurrent_sessions: int = 6
    last_checked: Optional[datetime] = None
    # Pinned certificate fingerprint; None means connections are unverified.
    tls_fingerprint: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True
