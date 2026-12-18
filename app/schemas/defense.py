# app/schemas/defense.py
#
# Defense events (CCDC-style scoring). See app/services/defense.py.

from datetime import datetime
from typing import Literal, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

State = Literal["setup", "running", "paused", "ended"]


class DefenseTeamOut(BaseModel):
    team_id: UUID
    name: str


class DefenseOut(BaseModel):
    event_id: UUID
    event_name: str
    checker: bool                       # is a service checker set up?
    state: State
    path_id: Optional[UUID] = None
    round_minutes: int
    weights: dict[str, float]           # every known check name, with its weight
    board_visible: bool
    public_key: Optional[str] = None    # managers only
    started_at: Optional[datetime] = None
    ended_at: Optional[datetime] = None
    rounds_scored: int = 0
    teams: list[DefenseTeamOut] = Field(default_factory=list)
    can_manage: bool = False


class DefenseIn(BaseModel):
    """Only the fields sent change. Weights and round length only before the start."""
    model_config = ConfigDict(extra="forbid")
    path_id: Optional[UUID] = None
    round_minutes: Optional[int] = Field(default=None, ge=1, le=240)
    weights: Optional[dict[str, float]] = None


class BoardIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    visible: bool


class PublicLinkIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    on: bool


class AdjustmentIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    team_id: UUID
    points: float = Field(ge=-10000, le=10000)
    reason: str = Field(min_length=3, max_length=300)


class AdjustmentOut(BaseModel):
    id: UUID
    team_id: UUID
    team_name: str
    kind: str
    points: float
    reason: str
    created_at: datetime


class DryRunCellOut(BaseModel):
    team: str
    service: str
    address: Optional[str] = None
    level: int
    max_level: int
    problem: str = ""


class DryRunOut(BaseModel):
    round: int
    cells: list[DryRunCellOut]
    left_out: list[str] = Field(default_factory=list)


class BoardServiceOut(BaseModel):
    service: str
    check_name: str
    state: Literal["up", "partly", "down"]
    level: int
    max_level: int
    uptime: float                       # points earned / possible, in percent
    points: float
    problem: Optional[str] = None       # not on the public board


class BoardTeamOut(BaseModel):
    rank: int
    team_id: Optional[UUID] = None      # not on the public board
    name: str
    score: float                        # service points + adjustments
    service_points: float
    adjustments: float
    possible: float
    percent: float
    services: list[BoardServiceOut]


class BoardOut(BaseModel):
    event_id: Optional[UUID] = None
    event_name: str
    state: State
    rounds: int
    round_minutes: int
    visible: bool
    checker_error: Optional[str] = None
    updated_at: datetime
    teams: list[BoardTeamOut]


class RoundPointOut(BaseModel):
    round: int
    at: datetime
    level: int
    max_level: int
    points: float
    problem: str = ""


class TeamServiceHistoryOut(BaseModel):
    service: str
    check_name: str
    weight: float
    rounds: list[RoundPointOut]


class TeamScoreOut(BaseModel):
    event_id: UUID
    event_name: str
    state: State
    board_visible: bool
    team: BoardTeamOut
    history: list[TeamServiceHistoryOut]
    adjustments: list[AdjustmentOut]


class MyDefenseOut(BaseModel):
    event_id: UUID
    event_name: str
    state: State
    team_id: UUID
    team_name: str
    score: float
    percent: float
    rank: Optional[int] = None          # only while the board is visible
    teams_in_event: int
