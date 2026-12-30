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
    kind: Literal["flag", "fixed", "blue"]
    question: Question
    team_id: Optional[UUID] = None      # whose box; none = nobody's
    box: Box = ""
    points: float = Field(ge=0, le=1000)
    answers: list[Answer] = Field(default_factory=list, max_length=20)    # fixed and blue
    # Blue only: the right answers of teams that have their own. The rest use `answers`.
    team_answers: dict[UUID, Annotated[list[Answer], Field(max_length=20)]] = Field(default_factory=dict,
                                                                                    max_length=50)
    shown: bool = False
    # Flags only: the box it goes to. A VM or container has all three. A registered box that
    # fetches its own flags has no vmid. None of them = put there by hand.
    asset_id: Optional[UUID] = None     # the Proxmox server, or the registered box
    vmid: Optional[int] = None
    place: Optional[Literal["user", "root"]] = None


class ObjectiveUpdate(BaseModel):
    """Only the fields sent change. The kind and the team never do."""
    model_config = ConfigDict(extra="forbid")
    question: Optional[Question] = None
    box: Optional[Box] = None
    points: Optional[float] = Field(default=None, ge=0, le=1000)
    answers: Optional[list[Answer]] = Field(default=None, max_length=20)
    team_answers: Optional[dict[UUID, Annotated[list[Answer], Field(max_length=20)]]] = Field(default=None,
                                                                                              max_length=50)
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
    # Blue questions: answers that differ per team (by team id), and which teams have
    # no right answer yet (they don't see the question) or no tries left.
    team_answers: dict[str, list[str]] = Field(default_factory=dict)
    unanswerable: list[str] = Field(default_factory=list)
    out_of_tries: list[str] = Field(default_factory=list)
    flag: Optional[str] = None                      # the current one
    flag_made_at: Optional[datetime] = None
    captured_by: list[str] = Field(default_factory=list)    # team names, in order
    # Where it goes on the box; None = by hand.
    path: Optional[str] = None
    server_name: str = ""
    vmid: Optional[int] = None
    # by_hand, new (nothing found yet), ok, off, gone, no_agent, failed, or silent (the helper is, or the box itself)
    box_state: str = "by_hand"
    box_detail: str = ""
    box_checked_at: Optional[datetime] = None
    next_flag_waiting: bool = False
    # helper or box (it fetched the flag itself); None = not on the box yet, or by hand
    box_via: Optional[Literal["helper", "box"]] = None
    helper_state: str = ""              # why the helper didn't write it, when box_via is box
    box_key: Optional[Literal["unregistered", "none", "open", "yes"]] = None   # can the box fetch the flag itself?


class FlagBox(BaseModel):
    vmid: Optional[int] = None          # None: a registered box
    name: str
    kind: str                           # lxc or qemu; a registered box: pi, vm, container or other
    running: bool
    hidden: bool                        # in the pool students can't see


class FlagServer(BaseModel):
    """A Proxmox server flags can go to, with its boxes as its helper last saw them.
    helper 'box': a registered box that fetches its own flags."""
    asset_id: UUID
    name: str
    team_id: Optional[UUID] = None
    helper: Literal["none", "silent", "old", "ok", "box"]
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


class SharingClueOut(BaseModel):
    """One flag two teams typed. The first team may have passed it on, or both read it."""
    question: str
    box: str
    owner_name: str = ""
    first_team: str
    first_user: str
    first_at: datetime
    later_team: str
    later_user: str
    later_at: datetime
    old_flag: bool                      # it had already been replaced when the later team typed it
    same_address: bool


class SharingPairOut(BaseModel):
    teams: list[str]
    clues: list[SharingClueOut]


class StaleFlagOut(BaseModel):
    """An expired flag that no other team had typed before."""
    question: str
    box: str
    owner_name: str = ""
    team: str
    username: str
    at: datetime


class SharingOut(BaseModel):
    close_minutes: int
    pairs: list[SharingPairOut]
    stale: list[StaleFlagOut]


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


class BlueQuestionOut(BaseModel):
    """A question a blue team answers about its own network."""
    id: UUID
    question: str
    points: float
    earned: Optional[float] = None      # None = not answered yet
    answered_by: str = ""
    tries_left: int


class SuggestedQuestion(BaseModel):
    """A blue question whose right answers the inventory knows."""
    question: str
    team_answers: dict[str, list[str]]  # by team id


class MyObjectivesOut(BaseModel):
    can_submit: bool                    # may this team submit in this event?
    tier_percents: list[float]
    tier_after_percent: float
    capture_by: str
    objectives: list[PlayerObjectiveOut]
    questions: list[BlueQuestionOut] = Field(default_factory=list)    # blue teams only
    questions_open: bool = False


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
    tries_left: Optional[int] = None    # blue questions only
