# app/schemas/objective.py
#
# Event objectives. See app/services/objectives.py.

from datetime import datetime
from typing import Annotated, Literal, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Answer = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Question = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=300)]
Box = Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)]
Outcome = Literal["captured", "logged", "again", "expired", "own", "wrong"]


class ObjectiveIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["flag", "fixed"]
    question: Question
    team_id: Optional[UUID] = None      # whose box; none = nobody's
    box: Box = ""
    points: float = Field(ge=0, le=1000)
    answers: list[Answer] = Field(default_factory=list, max_length=20)    # fixed only
    shown: bool = False
    # Flags only: the box the team's flag helper writes it to. All three, or none (put there by hand).
    asset_id: Optional[UUID] = None     # the Proxmox server
    vmid: Optional[int] = None
    place: Optional[Literal["user", "root"]] = None


class ObjectiveUpdate(BaseModel):
    """Only the fields sent change. The kind and the team never do."""
    model_config = ConfigDict(extra="forbid")
    question: Optional[Question] = None
    box: Optional[Box] = None
    points: Optional[float] = Field(default=None, ge=0, le=1000)
    answers: Optional[list[Answer]] = Field(default=None, min_length=1, max_length=20)
    shown: Optional[bool] = None


class ObjectiveOut(BaseModel):
    """The white cell's view."""
    id: UUID
    kind: str
    question: str
    team_id: Optional[UUID] = None
    team_name: str = ""
    box: str
    points: float
    answers: list[str]
    shown: bool
    flag: Optional[str] = None                      # the current one
    flag_made_at: Optional[datetime] = None
    captured_by: list[str] = Field(default_factory=list)    # team names, in order
    # Where the flag helper writes it; None = by hand.
    path: Optional[str] = None
    server_name: str = ""
    vmid: Optional[int] = None
    # by_hand, new (nothing found yet), ok, off, gone, no_agent, failed, or silent (the helper is)
    box_state: str = "by_hand"
    box_detail: str = ""
    box_checked_at: Optional[datetime] = None
    next_flag_waiting: bool = False


class FlagBox(BaseModel):
    vmid: int
    name: str
    kind: str                           # lxc or qemu
    running: bool
    hidden: bool                        # in the pool students can't see


class FlagServer(BaseModel):
    """A Proxmox server flags can go to, with its boxes as its helper last saw them."""
    asset_id: UUID
    name: str
    team_id: Optional[UUID] = None
    helper: Literal["none", "silent", "old", "ok"]
    boxes: list[FlagBox] = Field(default_factory=list)


class FlagAlertOut(BaseModel):
    id: UUID
    kind: Literal["deleted", "changed", "old", "rights"]
    team_name: str = ""
    box: str = ""
    question: str = ""
    first_at: datetime
    last_at: datetime
    times: int


class SubmissionOut(BaseModel):
    id: UUID
    at: datetime
    team_name: str
    username: str
    address: str
    typed: str
    outcome: Outcome
    question: str = ""
    box: str = ""
    owner_name: str = ""
    old_flag: bool = False              # it was a flag that had already been replaced
    place: Optional[int] = None
    points: float


class PlayerObjectiveOut(BaseModel):
    """What a player sees: shown objectives, and any their team has captured."""
    id: UUID
    kind: str
    question: str
    team_name: str = ""
    box: str
    points: float                       # full value
    captured: bool                      # by this team (or this player, if players capture)
    earned: float


class MyObjectivesOut(BaseModel):
    can_submit: bool                    # may this team submit in this event?
    tier_percents: list[float]
    tier_after_percent: float
    capture_by: str
    objectives: list[PlayerObjectiveOut]


class SubmitIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    team_id: UUID
    answer: Answer
    objective_id: Optional[UUID] = None     # the question it answers; a flag doesn't need one


class SubmitOut(BaseModel):
    outcome: Outcome
    message: str
    points: float
    place: Optional[int] = None
