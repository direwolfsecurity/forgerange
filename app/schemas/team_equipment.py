# app/schemas/team_equipment.py — range equipment given to teams (migration 016)

from __future__ import annotations

from typing import Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class EquipmentOut(BaseModel):
    """A range device as a team (or its players) sees it. Never a login."""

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
