# app/schemas/defense.py
#
# Defense events (CCDC-style scoring). See app/services/defense.py.

from datetime import datetime
from typing import Annotated, Literal, Optional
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
    # Part 2 (migration 035)
    greyctl: bool = False               # is greyctl set up?
    grey_snapshot: Optional[str] = None
    start_report: list[str] = Field(default_factory=list)   # managers only
    score_by_name: bool = False
    team_domains: dict[str, str] = Field(default_factory=dict)   # team uuid -> domain
    hostnames: dict[str, str] = Field(default_factory=dict)      # service id -> name (www)
    red_points: float = 25
    ir_points: float = 50
    # Freeze at End (migration 037)
    frozen_at: Optional[datetime] = None
    # Objectives (migration 040)
    tier_percents: list[float] = Field(default_factory=lambda: [100, 75, 50])
    tier_after_percent: float = 0
    capture_by: Literal["team", "player"] = "team"
    repeat_pays: bool = False
    who_submits: Literal["red", "any"] = "red"
    red_cap_percent: Optional[float] = 50       # null = no limit
    floor_at_zero: bool = True


class DefenseIn(BaseModel):
    """Only the fields sent change. Weights and round length only before the start."""
    model_config = ConfigDict(extra="forbid")
    path_id: Optional[UUID] = None
    round_minutes: Optional[int] = Field(default=None, ge=1, le=240)
    weights: Optional[dict[str, float]] = None
    score_by_name: Optional[bool] = None
    team_domains: Optional[dict[str, str]] = None
    hostnames: Optional[dict[str, str]] = None
    red_points: Optional[float] = Field(default=None, ge=0, le=1000)
    ir_points: Optional[float] = Field(default=None, ge=0, le=1000)
    tier_percents: Optional[list[Annotated[float, Field(ge=0, le=100)]]] = Field(
        default=None, min_length=1, max_length=20)
    tier_after_percent: Optional[float] = Field(default=None, ge=0, le=100)
    capture_by: Optional[Literal["team", "player"]] = None
    repeat_pays: Optional[bool] = None
    who_submits: Optional[Literal["red", "any"]] = None
    red_cap_percent: Optional[float] = Field(default=None, ge=0, le=1000)   # sent as null = no limit
    floor_at_zero: Optional[bool] = None


class StartIn(BaseModel):
    """What Start also does on the range. Both default to yes when they are set up."""
    model_config = ConfigDict(extra="forbid")
    grey_snapshot: bool = True          # greyctl: save the grey as it is now
    team_snapshots: bool = True         # Proxmox: snapshot every VM on each team's own server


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
    side: str = "blue"
    score: float                        # services + injects + incidents + questions + adjustments - red
    service_points: float
    adjustments: float
    injects: float = 0
    incidents: float = 0
    questions: float = 0                # blue questions about its own network
    red: float = 0                      # red hits against this blue team
    red_earned: float = 0               # what this team earned by attacking
    red_spared: float = 0               # kept off this team by the per-round limit (not on the public board)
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


class LiveEventOut(BaseModel):
    """A running or paused defense event. For a player: one their team is in
    (the frontend switches that player to competition mode). For the white
    cell: one they manage (team fields empty)."""
    event_id: UUID
    event_name: str
    state: Literal["running", "paused"]
    team_id: Optional[UUID] = None
    team_name: Optional[str] = None
    side: Optional[str] = None
    round: int                          # scored rounds so far (0 before the first)
    round_minutes: int
    started_at: Optional[datetime] = None
    last_round_at: Optional[datetime] = None
    next_round_at: Optional[datetime] = None   # an estimate; None while paused


# ------------------------------------------------------------------ red, injects, incidents

class RedRowIn(BaseModel):
    """One row of the red ledger, as tools/ledger-export.py writes it (CSV or JSON)."""
    time: str = ""
    team: str = ""
    operation: str = ""
    target_host: str = ""
    target_paw: str = ""
    tactic: str = ""
    technique_id: str = ""
    technique_name: str = ""
    ability: str = ""
    command: str = ""
    status: str = ""
    result: str = ""


class RedImportIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    rows: list[RedRowIn] = Field(max_length=20000)


class RedImportOut(BaseModel):
    added: int
    already: int
    not_a_hit: int
    outside_event: int
    no_team: list[str]


class RedFindingIn(BaseModel):
    """A hit the white cell types in (a human red team member's action, say)."""
    model_config = ConfigDict(extra="forbid")
    team_id: UUID
    happened_at: Optional[datetime] = None
    technique_id: str = Field(default="", max_length=40)
    technique_name: str = Field(default="", max_length=200)
    target: str = Field(default="", max_length=200)
    note: str = Field(min_length=3, max_length=500)
    points: Optional[float] = Field(default=None, ge=0, le=1000)


class RedFindingUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Optional[Literal["counted", "dismissed"]] = None
    points: Optional[float] = Field(default=None, ge=0, le=1000)
    note: Optional[str] = Field(default=None, max_length=500)


class RedFindingOut(BaseModel):
    id: UUID
    team_id: Optional[UUID] = None
    team_name: str
    happened_at: datetime
    tactic: str
    technique_id: str
    technique_name: str
    target: str
    ability: str
    operation: str
    source: str
    status: str
    points: float
    note: str
    red_team_id: Optional[UUID] = None
    red_team_name: str = ""


# ------------------------------------------------------------ red/blue sides and agents

class SideOut(BaseModel):
    team_id: UUID
    name: str
    side: str


class SideIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    side: Literal["blue", "red"]


class RedAgentIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    red_team_id: UUID
    handle: str = Field(min_length=1, max_length=40)
    user_id: Optional[UUID] = None


class RedAgentOut(BaseModel):
    id: UUID
    red_team_id: UUID
    team_name: str
    handle: str
    token: str
    user_id: Optional[UUID] = None
    user_name: str = ""
    boxes: int = 0            # how many boxes this token has called home from
    owned: int = 0           # how many of those are on a blue team (scored)


class BeaconBoxOut(BaseModel):
    box_host: str
    box_address: str
    privilege: str
    blue_team_name: str = ""
    first_seen: datetime
    last_seen: datetime
    pings: int


class MyRedOut(BaseModel):
    beacon_url: str
    agents: list[RedAgentOut]
    boxes: list[BeaconBoxOut]


class ClaimIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    agent_id: UUID
    blue_team_id: UUID
    target: str = Field(default="", max_length=200)
    note: str = Field(min_length=3, max_length=500)


class InjectIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(min_length=1, max_length=200)
    body: str = Field(default="", max_length=20000)
    points: float = Field(default=25, ge=0, le=1000)
    due_minutes: Optional[int] = Field(default=None, ge=1, le=10080)   # after release


class InjectUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: Optional[str] = Field(default=None, min_length=1, max_length=200)
    body: Optional[str] = Field(default=None, max_length=20000)
    points: Optional[float] = Field(default=None, ge=0, le=1000)
    due_minutes: Optional[int] = Field(default=None, ge=1, le=10080)


class InjectAnswerOut(BaseModel):
    id: UUID
    team_id: UUID
    team_name: str
    answer: str
    submitted_at: datetime
    late: bool
    score: Optional[float] = None
    feedback: str = ""


class InjectOut(BaseModel):
    id: UUID
    title: str
    body: str
    points: float
    released_at: Optional[datetime] = None
    due_at: Optional[datetime] = None
    due_minutes: Optional[int] = None    # white cell, before release
    answers: list[InjectAnswerOut] = Field(default_factory=list)   # white cell: all; a team: its own


class AnswerIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    team_id: UUID
    answer: str = Field(min_length=1, max_length=20000)


class ScoreIn(BaseModel):
    """The white cell's score for an inject answer or an incident report."""
    model_config = ConfigDict(extra="forbid")
    score: Optional[float] = Field(default=None, ge=0, le=1000)   # None = not scored
    feedback: str = Field(default="", max_length=2000)
    finding_id: Optional[UUID] = None    # incident reports only: the red hit it matches


class IncidentIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    team_id: UUID
    title: str = Field(min_length=1, max_length=200)
    detected_at: Optional[datetime] = None
    target: str = Field(default="", max_length=200)
    technique_id: str = Field(default="", max_length=40)
    summary: str = Field(min_length=10, max_length=20000)
    actions: str = Field(default="", max_length=20000)


class IncidentOut(BaseModel):
    id: UUID
    team_id: UUID
    team_name: str
    title: str
    detected_at: Optional[datetime] = None
    target: str
    technique_id: str
    summary: str
    actions: str
    submitted_at: datetime
    score: Optional[float] = None
    max_points: float
    feedback: str = ""
    finding_id: Optional[UUID] = None    # white cell only
    alert_id: Optional[UUID] = None      # white cell only: the range sensor alert it matches


# ------------------------------------------------------------ event history (migration 037)

class HistoryEventOut(BaseModel):
    event_id: UUID
    name: str
    ended_at: Optional[datetime] = None
    teams_in_event: int


class HistoryCellOut(BaseModel):
    team_name: str
    side: str
    rank: int
    teams_in_event: int
    total: float
    percent: float              # service points out of possible
    red_earned: float


class HistoryRowOut(BaseModel):
    id: UUID                    # team id or user id
    name: str
    cells: dict[str, HistoryCellOut]   # event uuid -> result


class HistoryOut(BaseModel):
    events: list[HistoryEventOut]
    teams: list[HistoryRowOut]
    players: list[HistoryRowOut]
