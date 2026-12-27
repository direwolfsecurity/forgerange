# app/schemas/range_asset.py
#
# Range asset inventory. Every schema forbids unknown fields, so a request
# that sends "password" (or any other extra field) is refused, not dropped.
# Free text is also checked for things that look like a secret.

from __future__ import annotations

import ipaddress
import re
from datetime import datetime
from typing import Literal, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

AssetKind = Literal[
    "switch", "router", "firewall", "hypervisor", "vm", "container",
    "pi", "appliance", "other",
]
AssetZone = Literal[
    "core", "grey", "white", "red", "seat", "targets", "city", "infrastructure",
]
AssetStatus = Literal[
    "planned", "building", "built", "verified", "not_deployed", "retired",
]

# Order used for lists and the page (the network from the middle out).
ZONE_ORDER: list[str] = [
    "core", "grey", "white", "red", "seat", "targets", "city", "infrastructure",
]

NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,62}$")
# Oxidized's model (ios, asa, ...) and group (core, edge, firepower, ...): the
# same rules the backup server checks (oxidized-api, range repo).
OXIDIZED_MODEL_RE = re.compile(r"^[a-z0-9_]{1,30}$")
OXIDIZED_GROUP_RE = re.compile(r"^[a-z0-9_-]{1,30}$")

# Who added a device (migration 031). Only "hand" and "import" come from people;
# the rest are written by ForgeRange when it builds or adds something.
AddedBy = Literal[
    "hand", "import", "core_build", "proxmox_server", "practice_setup", "backup_server",
    "self_register",
]

# "password: x", "secret=x", "enable secret 5 $1$...", "token: x" and friends.
SECRET_RE = re.compile(
    r"(?i)(\b(pass(word|wd|phrase)?|pwd|secret|api[_-]?key|token)\b\s*[:=]"
    r"|\bsecret\s+[0-9]\s+\S"
    r"|\$[1-9][a-z]?\$\S{4,})"
)


def refuse_secrets(value: Optional[str]) -> Optional[str]:
    """Raise if the text looks like it holds a password or hash."""
    if value and SECRET_RE.search(value):
        raise ValueError(
            "this looks like a password or secret. The inventory never holds"
            " passwords: keep them in your password manager"
        )
    return value


def check_ip(value: Optional[str]) -> Optional[str]:
    """A full IP address, so a typo like 172.16.11 is caught."""
    if value is None or value == "":
        return None
    try:
        return str(ipaddress.ip_address(value.strip()))
    except ValueError:
        raise ValueError(f"{value!r} is not a full IP address (example: 172.16.11.10)")


def check_network(value: Optional[str]) -> Optional[str]:
    if value is None or value == "":
        return None
    try:
        return str(ipaddress.ip_network(value.strip(), strict=True))
    except ValueError:
        raise ValueError(f"{value!r} is not a network (example: 192.168.101.0/24)")


class AssetAddress(BaseModel):
    model_config = ConfigDict(extra="forbid")

    address: str
    # The network size, like the 30 in 172.31.101.2/30. Left out = /24.
    # The network map uses it to tell which devices share a network.
    prefix: Optional[int] = Field(default=None, ge=8, le=32)
    vlan: Optional[int] = Field(default=None, ge=1, le=4094)
    label: Optional[str] = Field(default=None, max_length=40)

    @model_validator(mode="before")
    @classmethod
    def _split_prefix(cls, data):
        """Accept "172.31.101.2/30" as address 172.31.101.2, prefix 30."""
        if isinstance(data, dict) and isinstance(data.get("address"), str) and "/" in data["address"]:
            ip, _, size = data["address"].partition("/")
            if not size.strip().isdigit():
                raise ValueError(f"{data['address']!r}: the part after / must be a number (example: /30)")
            if data.get("prefix") not in (None, int(size)):
                raise ValueError(f"{data['address']!r} and prefix {data['prefix']} disagree")
            data = {**data, "address": ip.strip(), "prefix": int(size)}
        return data

    @field_validator("address")
    @classmethod
    def _address(cls, v: str) -> str:
        out = check_ip(v)
        if out is None:
            raise ValueError("address is required")
        return out

    @field_validator("label")
    @classmethod
    def _label(cls, v: Optional[str]) -> Optional[str]:
        return refuse_secrets(v.strip() if v else None) or None


TEXT_FIELDS = (
    "role", "platform", "host", "login_user", "ssh_alias", "build_guide",
    "oxidized_name", "check_name", "greyctl_name", "notes",
)


class _AssetFields(BaseModel):
    """Validation shared by create and update."""

    model_config = ConfigDict(extra="forbid")

    @field_validator("name", check_fields=False)
    @classmethod
    def _name(cls, v):
        if v is None:
            return v
        v = v.strip()
        if not NAME_RE.match(v):
            raise ValueError(
                "use letters, numbers, dot, dash or underscore (example: edge-1)"
            )
        return v

    @field_validator("mgmt_address", check_fields=False)
    @classmethod
    def _mgmt(cls, v):
        return check_ip(v)

    @field_validator("seat_network", check_fields=False)
    @classmethod
    def _seat(cls, v):
        return check_network(v)

    @field_validator("oxidized_model", "oxidized_group", check_fields=False)
    @classmethod
    def _oxidized(cls, v, info):
        if v is None:
            return v
        v = v.strip().lower()
        if v == "":
            return None
        rule = OXIDIZED_MODEL_RE if info.field_name == "oxidized_model" else OXIDIZED_GROUP_RE
        if not rule.match(v):
            raise ValueError("lowercase letters, numbers and _ (examples: ios, asa, firepower)")
        return v

    @field_validator(*TEXT_FIELDS, check_fields=False)
    @classmethod
    def _text(cls, v):
        if isinstance(v, str):
            v = v.strip()
        return refuse_secrets(v)


class RangeAssetBase(_AssetFields):
    name: str = Field(max_length=63)
    kind: AssetKind
    zone: AssetZone
    role: str = Field(default="", max_length=300)
    platform: Optional[str] = Field(default=None, max_length=120)
    mgmt_address: Optional[str] = None
    addresses: list[AssetAddress] = Field(default_factory=list, max_length=32)
    seat_network: Optional[str] = None
    host: Optional[str] = Field(default=None, max_length=120)
    login_user: Optional[str] = Field(default=None, max_length=64)
    ssh_alias: Optional[str] = Field(default=None, max_length=64)
    build_guide: Optional[str] = Field(default=None, max_length=300)
    status: AssetStatus = "planned"
    oxidized_name: Optional[str] = Field(default=None, max_length=120)
    oxidized_model: Optional[str] = Field(default=None, max_length=30)
    oxidized_group: Optional[str] = Field(default=None, max_length=30)
    ssh_port: Optional[int] = Field(default=None, ge=1, le=65535)
    check_name: Optional[str] = Field(default=None, max_length=120)
    greyctl_name: Optional[str] = Field(default=None, max_length=120)
    notes: str = Field(default="", max_length=4000)


class RangeAssetCreate(RangeAssetBase):
    pass


class RangeAssetUpdate(_AssetFields):
    """Send only the fields to change."""

    name: Optional[str] = Field(default=None, max_length=63)
    kind: Optional[AssetKind] = None
    zone: Optional[AssetZone] = None
    role: Optional[str] = Field(default=None, max_length=300)
    platform: Optional[str] = Field(default=None, max_length=120)
    mgmt_address: Optional[str] = None
    addresses: Optional[list[AssetAddress]] = Field(default=None, max_length=32)
    seat_network: Optional[str] = None
    host: Optional[str] = Field(default=None, max_length=120)
    login_user: Optional[str] = Field(default=None, max_length=64)
    ssh_alias: Optional[str] = Field(default=None, max_length=64)
    build_guide: Optional[str] = Field(default=None, max_length=300)
    status: Optional[AssetStatus] = None
    oxidized_name: Optional[str] = Field(default=None, max_length=120)
    oxidized_model: Optional[str] = Field(default=None, max_length=30)
    oxidized_group: Optional[str] = Field(default=None, max_length=30)
    ssh_port: Optional[int] = Field(default=None, ge=1, le=65535)
    check_name: Optional[str] = Field(default=None, max_length=120)
    greyctl_name: Optional[str] = Field(default=None, max_length=120)
    notes: Optional[str] = Field(default=None, max_length=4000)


class RangeAssetOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    kind: str
    zone: str
    role: str
    platform: Optional[str]
    mgmt_address: Optional[str]
    addresses: list[AssetAddress]
    seat_network: Optional[str]
    host: Optional[str]
    login_user: Optional[str]
    ssh_alias: Optional[str]
    build_guide: Optional[str]
    status: str
    oxidized_name: Optional[str]
    oxidized_model: Optional[str] = None
    oxidized_group: Optional[str] = None
    ssh_port: Optional[int] = None
    check_name: Optional[str]
    greyctl_name: Optional[str]
    notes: str
    added_by: str = "hand"
    added_ref: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    @field_validator("mgmt_address", "seat_network", mode="before")
    @classmethod
    def _as_str(cls, v):
        return None if v is None else str(v)


class RangeAssetImportIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    csv: str = Field(max_length=1_000_000)
    # False = preview only (nothing is saved).
    apply: bool = False


class ImportRowError(BaseModel):
    line: int
    name: Optional[str]
    message: str


class RangeAssetImportOut(BaseModel):
    applied: bool
    created: list[str]
    updated: list[str]
    unchanged: list[str]
    errors: list[ImportRowError]


# ---------------------------------------------------------------- live status

class AssetBackupOut(BaseModel):
    # success | no_connection | fail | never | not_in_oxidized
    status: str
    last_end: Optional[str]
    late: bool


class AssetLiveOut(BaseModel):
    # up | degraded (team servers only) | down | no_address
    # not_checked: not deployed, retired, or a team server the service checker has no result for
    reach: str
    how: Optional[str]  # "ping", "tcp/PORT" or "service checker"
    ms: Optional[float]
    backup: Optional[AssetBackupOut]


class OxidizedSummaryOut(BaseModel):
    configured: bool
    error: Optional[str]
    healthy: Optional[bool]
    devices: Optional[int]
    ok: Optional[int]
    failing: list[str]
    late: list[str]


class RangeStatusOut(BaseModel):
    checked_at: datetime
    oxidized: OxidizedSummaryOut
    # Keyed by asset id.
    assets: dict[str, AssetLiveOut]
