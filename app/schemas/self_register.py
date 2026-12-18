# app/schemas/self_register.py
#
# Enrollment codes and what dw-register sends (app/services/self_register.py).

from datetime import datetime
from typing import Literal, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

# Kept small on purpose: these come from student machines.
Word = Field(default="", max_length=120)


class EnrollCodeIn(BaseModel):
    hours: int = Field(default=24, ge=1, le=24 * 14)
    uses: int = Field(default=10, ge=1, le=50)
    label: str = Field(default="", max_length=80)


class RedCodeIn(EnrollCodeIn):
    pass


class EnrollCodeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    side: str
    team_id: Optional[UUID] = None
    team_name: Optional[str] = None
    label: str
    uses_left: int
    expires_at: datetime
    created_at: datetime
    last_used_at: Optional[datetime] = None
    # Only right after it was made: the code is never stored.
    code: Optional[str] = None


class BoxAddress(BaseModel):
    address: str = Field(max_length=64)
    interface: str = Field(default="", max_length=32)


class BoxService(BaseModel):
    service: str = Field(pattern=r"^[a-z0-9_-]{1,30}$")
    port: int = Field(ge=1, le=65535)
    proto: Literal["tcp", "udp"] = "tcp"
    address: Optional[str] = Field(default=None, max_length=64)


class EnrollIn(BaseModel):
    """What dw-register sends."""

    # Empty: ForgeRange picks the team from the box's address.
    code: str = Field(default="", max_length=40)
    hostname: str = Field(min_length=1, max_length=63)
    machine_id: str = Field(min_length=8, max_length=64)
    kind: Literal["vm", "container", "pi", "other"] = "vm"
    platform: str = Word
    role: str = Word
    login_user: str = Field(default="", max_length=32)
    mgmt_address: Optional[str] = Field(default=None, max_length=64)
    addresses: list[BoxAddress] = Field(default_factory=list, max_length=16)
    services: list[BoxService] = Field(default_factory=list, max_length=20)
    package: str = Field(default="", max_length=40)
    package_version: str = Field(default="", max_length=40)


class EnrollOut(BaseModel):
    asset_name: str
    created: bool
    side: str
    zone: str
    team: Optional[str] = None
    marker: Optional[str] = None
    services: int


class BeaconIn(BaseModel):
    """What dw-beacon sends from a box the red cell has taken."""

    token: str = Field(min_length=1, max_length=64)
    host: str = Field(default="", max_length=120)
    user: str = Field(default="", max_length=64)
    privilege: str = Field(default="user", max_length=16)
    uname: str = Field(default="", max_length=120)
    addresses: str = Field(default="", max_length=400)
    agent: str = Field(default="", max_length=40)
    version: str = Field(default="", max_length=20)


class AssetServiceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    service: str
    address: str
    port: int
    proto: str


class TeamServiceOut(AssetServiceOut):
    team_id: UUID
    team_name: str
    asset_name: str
    marker: Optional[str] = None
