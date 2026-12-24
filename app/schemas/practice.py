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
    environment: str = ""  # what the student is up against at this level ("": nothing changes)


class PlayedOut(BaseModel):
    """The student's own finished tries of a lab, for its card: how many, the
    last one's score and when, and the best score. Only their own."""

    tries: int
    last_score: int
    last_level_name: str
    last_played_at: datetime
    best_score: int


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
    played: Optional[PlayedOut] = None   # None: the student has not finished a try yet


class MachineOut(BaseModel):
    id: str
    role: Literal["attacker", "target"]
    ip: Optional[str]                    # None: finding it is part of the lab (Expert)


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
    environment: str = ""
    lab_machines: list[MachineOut]
    lab_tasks: list[TaskOut]
    changes: list[dict] = Field(default_factory=list)


class RunStartIn(BaseModel):
    level: int = Field(1, ge=1, le=5)


class RunMachineOut(BaseModel):
    id: str
    role: str
    ip: Optional[str]


class QuestionStateOut(BaseModel):
    correct: bool
    tries: int
    points: int


class RunOut(BaseModel):
    """A student's lab run. Never holds the plan, flags, server, VMIDs or error detail."""

    id: UUID
    lab_id: Optional[UUID]
    title: str
    level: int
    level_name: str
    state: str
    progress: str
    failed: bool
    stop_reason: Optional[str]
    queue_position: Optional[int]
    created_at: datetime
    ready_at: Optional[datetime]
    expires_at: Optional[datetime]
    stopped_at: Optional[datetime]
    seconds_left: Optional[int]
    extended: bool
    can_extend: bool
    console: bool
    environment: str = "Instructions only"   # what was deployed, in words; never the port
    machines: list[RunMachineOut]
    # Step 5: answers and hints. answers: question id -> how it went (never the
    # text typed); hints: task id -> the hint text, for hints already taken.
    score: int = 0
    total_points: int = 0
    answers: dict[str, QuestionStateOut] = {}
    hints: dict[str, str] = {}
    done: bool = False


class AnswerIn(BaseModel):
    question: str = Field(..., min_length=1, max_length=80)
    answer: str = Field(..., max_length=400)


class AnswerOut(BaseModel):
    question: str
    correct: bool
    already: bool
    tries: int
    points: int
    score: int
    total_points: int
    done: bool


class HintIn(BaseModel):
    task: str = Field(..., min_length=1, max_length=80)


class HintOut(BaseModel):
    task: str
    hint: str
    first: bool


class ConsoleTicketOut(BaseModel):
    """The Kali screen: the socket to open (within a minute, once) and the
    one-time VNC password the console asks for."""
    ws_path: str
    password: str
