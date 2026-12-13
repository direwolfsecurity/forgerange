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


class PathStepOut(BaseModel):
    id: str
    title: str
    phase: str = ""
    learn: list[PathRefOut] = Field(default_factory=list)
    labs: list[PathRefOut] = Field(default_factory=list)
    passed: bool = False               # signed off for my team (or me)
    passed_at: Optional[datetime] = None
    note: str = ""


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
    next_step: Optional[str] = None    # the first step not passed yet
    teacher: bool = False              # can see teacher notes and sign steps off
    doc_files: dict[str, str] = Field(default_factory=dict)  # doc file name -> step or guide id (for links)


class PathDocOut(BaseModel):
    id: str
    title: str
    markdown: str


class SignoffCellOut(BaseModel):
    step_id: str
    signed_at: datetime
    note: str = ""


class PathTeamRowOut(BaseModel):
    team_id: UUID
    name: str
    class_id: Optional[UUID] = None
    passed: list[SignoffCellOut] = Field(default_factory=list)


class PathTeamsOut(BaseModel):
    steps: list[PathGuideOut]          # id + title, in order
    teams: list[PathTeamRowOut]


class SignoffIn(BaseModel):
    step_id: str = Field(min_length=1, max_length=64)
    team_id: UUID
    passed: bool
    note: str = Field(default="", max_length=300)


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
