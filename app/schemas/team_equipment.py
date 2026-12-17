# app/schemas/team_equipment.py — range equipment given to teams (migration 016)

from __future__ import annotations

from datetime import datetime
from typing import Literal, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ServiceOut(BaseModel):
    """One thing a device serves (asset_services): website on TCP 80, ..."""

    id: UUID
    service: str
    address: str
    port: int
    proto: str


class EquipmentOut(BaseModel):
    """A range device as a team (or its players) sees it. Never a login.

    The team page splits these in two. Hardware: anything with a power plug
    (firewall, router, Proxmox host, Pi, PLC). Servers: virtual machines and
    containers (is_server), shown under the hardware they run on."""

    id: UUID
    name: str
    kind: str
    zone: str
    role: str
    platform: Optional[str]
    mgmt_address: Optional[str]
    seat_network: Optional[str]
    seat: Optional[int]  # 101 for 192.168.101.0/24 (rangeplay's seat number)
    status: str
    team_id: Optional[UUID] = None
    # None when the team belongs to another organization (multi-org) and the
    # caller is not a platform admin: they see "taken", not by whom.
    team_name: Optional[str] = None

    # Filled in for a team's own list (GET /api/teams/{id}/equipment and
    # /api/me/teams), left empty in the instructor's device picker.
    is_server: bool = False
    # The host field of the inventory, as typed (or set on the team page).
    host: Optional[str] = None
    # What a server runs on: host, or else the team's only Proxmox host
    # (then runs_on_guessed is true).
    runs_on: Optional[str] = None
    runs_on_guessed: bool = False
    services: list[ServiceOut] = []
    added_by: str = "hand"
    # Self-registered boxes only: the team marker they were given, and the
    # last time dw-register ran on them.
    marker: Optional[str] = None
    last_check_in: Optional[datetime] = None


class ServerHostIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # The name of one of the team's Proxmox hosts, or null for "not known".
    host: Optional[str] = Field(default=None, max_length=120)


class LiveOut(BaseModel):
    """Is it answering? reach: up, down, no_address, or not_checked
    (switched off on purpose, or a UDP service, which a connect can't test)."""

    reach: Literal["up", "down", "no_address", "not_checked"]
    how: Optional[str] = None


class TeamLiveOut(BaseModel):
    checked_at: datetime
    # Keyed by device id, and by service id.
    devices: dict[str, LiveOut]
    services: dict[str, LiveOut]


class TeamEquipmentIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # The team's whole set: devices not listed are taken off the team.
    asset_ids: list[UUID] = Field(default_factory=list, max_length=500)


class MemberOut(BaseModel):
    username: str
    avatar_url: Optional[str] = None


class MyTeamOut(BaseModel):
    team_id: UUID
    name: str
    color: Optional[str]
    members: list[str]  # usernames (aliases)
    people: list[MemberOut] = []  # the same members, with their pictures
    equipment: list[EquipmentOut]
