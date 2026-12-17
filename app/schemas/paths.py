# app/schemas/paths.py
#
# Paths (migration 030): ordered steps with a story, and teacher sign-offs.

from datetime import date, datetime
from typing import Literal, Optional
from uuid import UUID

from pydantic import BaseModel, Field


class PathRefOut(BaseModel):
    """A Learn pack or Practice lab a step points at, and how far I got with it."""
    key: str
    title: str
    type: Optional[str] = None
    id: Optional[UUID] = None          # None: not loaded on this server (or hidden)
    done: bool = False
    tried: bool = False


class PathTaskOut(BaseModel):
    """A build task inside a step (S1, N2, B1...), from the step's guide."""
    id: str
    title: str
    done: bool = False                 # ticked by my team
    done_at: Optional[datetime] = None


class PathStepOut(BaseModel):
    id: str
    title: str
    phase: str = ""
    learn: list[PathRefOut] = Field(default_factory=list)
    labs: list[PathRefOut] = Field(default_factory=list)
    passed: bool = False               # signed off for my team (or me)
    passed_at: Optional[datetime] = None
    note: str = ""
    tasks: list[PathTaskOut] = Field(default_factory=list)


class PathGuideOut(BaseModel):
    id: str
    title: str
    audience: Literal["everyone", "teachers"] = "everyone"


class PathSummaryOut(BaseModel):
    id: UUID
    key: str
    title: str
    summary: str
    version: str
    unit: str
    steps: int
    passed: int = 0
    active: bool = True
    publisher: str = ""
    authors: list[str] = Field(default_factory=list)
    license: str = ""
    released: Optional[date] = None
    source_ref: str = ""
    loaded_at: Optional[datetime] = None


class PathDetailOut(PathSummaryOut):
    intro: str = ""                    # Markdown, teacher sections removed for students
    step_list: list[PathStepOut] = Field(default_factory=list)
    guides: list[PathGuideOut] = Field(default_factory=list)
    team_id: Optional[UUID] = None
    team_name: Optional[str] = None
    next_step: Optional[str] = None    # the step the teacher set, else the first not passed
    current_step: Optional[str] = None # the step the teacher set my team to
    seat: Optional[int] = None         # my team's company network (105 = 192.168.105.0/24)
    teacher: bool = False              # can see teacher notes and sign steps off
    doc_files: dict[str, str] = Field(default_factory=dict)  # doc file name -> step or guide id (for links)


class PathDocOut(BaseModel):
    id: str
    title: str
    markdown: str
    seat: Optional[int] = None         # the company network filled into the text
    team_name: Optional[str] = None


class SignoffCellOut(BaseModel):
    step_id: str
    signed_at: datetime
    note: str = ""


class PathTeamRowOut(BaseModel):
    team_id: UUID
    name: str
    class_id: Optional[UUID] = None
    passed: list[SignoffCellOut] = Field(default_factory=list)
    seat: Optional[int] = None         # set by the teacher
    suggested_seat: Optional[int] = None   # from the team's equipment
    seat_options: list[int] = Field(default_factory=list)
    current_step: Optional[str] = None
    tasks_done: int = 0                # of the current step's tasks
    tasks_total: int = 0


class PathTeamsOut(BaseModel):
    steps: list[PathGuideOut]          # id + title, in order
    teams: list[PathTeamRowOut]


class SignoffIn(BaseModel):
    step_id: str = Field(min_length=1, max_length=64)
    team_id: UUID
    passed: bool
    note: str = Field(default="", max_length=300)


class TaskTickIn(BaseModel):
    team_id: UUID
    step_id: str = Field(min_length=1, max_length=64)
    task_id: str = Field(min_length=1, max_length=8)
    done: bool


class TeamStateIn(BaseModel):
    """Only the fields sent change. seat null clears it (the suggestion from
    the team's equipment is used again)."""
    team_id: UUID
    seat: Optional[int] = Field(default=None, ge=1, le=254)
    current_step: Optional[str] = Field(default=None, max_length=64)


class TeamStateAllIn(BaseModel):
    current_step: str = Field(min_length=1, max_length=64)
    class_id: Optional[UUID] = None


class PathServiceOut(BaseModel):
    """One service a team registered by passing a step."""
    id: str                            # website, dns, mail...
    title: str
    address_template: str              # 192.168.{seat}.80
    address: Optional[str] = None      # 192.168.105.80; None while the team has no company network
    ports: list[str] = Field(default_factory=list)   # tcp/80, udp/53
    source: str = "grey"               # grey: checked from the range; inside: from the team's Proxmox
    ping: bool = True                  # level 1 applies (Tier 9 turns ping off)
    step_id: str                       # the step that added it
    changed_in: str                    # the step that last changed it
    since: datetime                    # that step's sign-off: the service's round 0


class PathServiceTeamOut(BaseModel):
    team_id: UUID
    name: str
    class_id: Optional[UUID] = None
    seat: Optional[int] = None
    services: list[PathServiceOut] = Field(default_factory=list)


class PathServicesOut(BaseModel):
    path_key: str
    version: str
    teams: list[PathServiceTeamOut]


class PathActiveIn(BaseModel):
    active: bool


class PathLoadIn(BaseModel):
    repo: Optional[str] = None
    ref: str = Field(min_length=1, max_length=120)


class PathLoadProblemOut(BaseModel):
    key: str
    errors: list[str]


class PathLoadOut(BaseModel):
    source_ref: str
    loaded: list[PathSummaryOut]
    problems: list[PathLoadProblemOut]


# ---------------------------------------------------------- tier progress (grading evidence)

class ProgressCellOut(BaseModel):
    """One team x one step: when the teacher signed it off, and the team's ticks."""
    step_id: str
    signed_at: Optional[datetime] = None
    ticks_done: int = 0
    ticks_total: int = 0
    first_tick_at: Optional[datetime] = None
    last_tick_at: Optional[datetime] = None


class ProgressServicesOut(BaseModel):
    """What the service checker last found for the team (unscored)."""
    up: int = 0
    total: int = 0
    regressed: int = 0
    checked_at: Optional[datetime] = None


class ProgressTeamOut(BaseModel):
    team_id: UUID
    name: str
    class_id: Optional[UUID] = None
    current_step: Optional[str] = None
    passed: int = 0
    cells: list[ProgressCellOut] = Field(default_factory=list)
    last_activity_at: Optional[datetime] = None
    services: Optional[ProgressServicesOut] = None


class PathProgressOut(BaseModel):
    steps: list[PathGuideOut]
    teams: list[ProgressTeamOut]
    checker: Literal["off", "ok", "error"] = "off"
    checker_error: Optional[str] = None
