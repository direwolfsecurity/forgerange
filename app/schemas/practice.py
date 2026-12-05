# app/schemas/practice.py
#
# Practice labs (pack type "lab", migration 024): what a student sees before
# playing. Never answers, flags, setup steps or hint text.

from datetime import date, datetime
from typing import Literal, Optional
from uuid import UUID

from pydantic import BaseModel, Field


class LevelOut(BaseModel):
    level: int
    name: str
    hints: bool          # this lab offers hints at this level


class PracticeLabOut(BaseModel):
    id: UUID
    key: str
    title: str
    summary: str
    version: str
    level: str           # the pack's difficulty word (intro, core, advanced)
    minutes: int
    frameworks: list[str]
    tags: list[str]
    tasks: int
    questions: int
    total_points: int
    machines: int
    publisher: str = ""
    authors: list[str] = Field(default_factory=list)
    license: str = ""
    released: Optional[date] = None
    added_at: datetime
    updated_at: datetime


class MachineOut(BaseModel):
    id: str
    role: Literal["attacker", "target"]
    ip: str


class QuestionOut(BaseModel):
    id: str
    ask: str
    points: int
    kind: Literal["text", "flag"]


class TaskOut(BaseModel):
    id: str
    title: Optional[str] = None          # hidden at Expert
    text: dict[str, str]                 # goal, tool, do, expect: only the parts this level shows
    hint_available: bool
    questions: list[QuestionOut]


class PracticeLabDetailOut(PracticeLabOut):
    levels: list[LevelOut]
    shown_level: int
    level_name: str
    objective: Optional[str] = None
    intro: Optional[str] = None
    lab_machines: list[MachineOut]
    lab_tasks: list[TaskOut]
    changes: list[dict] = Field(default_factory=list)
