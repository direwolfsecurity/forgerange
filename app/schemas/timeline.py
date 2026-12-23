# app/schemas/timeline.py
#
# The defense event timeline (app/routes/defense_timeline.py).

from __future__ import annotations

from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class TimelineEntryOut(BaseModel):
    at: datetime
    kind: str            # service, red, beacon, alert, incident
    title: str
    detail: str = ""
    tone: str = "info"   # info, warn, bad, good
    ref_id: Optional[str] = None
    count: int = 1
    links: list[str] = []


class TimelineTeamOut(BaseModel):
    id: UUID
    name: str


class SensorStateOut(BaseModel):
    configured: bool
    error: str = ""
    pulled_until: Optional[datetime] = None
    networks: list[str] = []     # the team's seat networks the sensor is asked about


class TimelineOut(BaseModel):
    team_id: UUID
    team_name: str
    state: str
    manager: bool
    teams: list[TimelineTeamOut]
    sensor: SensorStateOut
    entries: list[TimelineEntryOut]
    cut: bool = False


class SensorAlertOut(BaseModel):
    id: UUID
    team_id: Optional[UUID] = None
    at: datetime
    sid: int
    signature: str
    category: str
    severity: int
    src: str
    sport: Optional[int] = None
    dst: str
    dport: Optional[int] = None
    proto: str


class IncidentAlertIn(BaseModel):
    """The white cell matches an incident report to a range sensor alert (None = no alert)."""
    model_config = ConfigDict(extra="forbid")
    alert_id: Optional[UUID] = None
