# app/schemas/learn.py
#
# Learn (migration 020): the Content library, flash card packs, attempts.

from datetime import date, datetime
from typing import Any, Literal, Optional
from uuid import UUID

from pydantic import BaseModel, Field


class ReleaseOut(BaseModel):
    ref: str
    label: str
    kind: str


class ChangeOut(BaseModel):
    version: str
    date: str
    notes: str


class CreditsOut(BaseModel):
    """Who puts a pack out and when. Empty for packs loaded before migration 022."""
    publisher: str = ""
    authors: list[str] = Field(default_factory=list)
    license: str = ""
    released: Optional[date] = None


class PreviewPackOut(BaseModel):
    key: str
    title: str
    type: Optional[str] = None
    version: Optional[str] = None
    loaded_version: Optional[str] = None
    loaded_active: Optional[bool] = None
    items: int
    # elsewhere: this pack id was loaded from another repo, so this one can't replace it
    status: Literal["new", "update", "same", "older", "invalid", "elsewhere"]
    loaded_from: Optional[str] = None
    errors: list[str]
    unknown_refs: list[str]
    publisher: Optional[str] = None
    released: Optional[str] = None
    # What changed since the loaded version (the first entries for a new pack).
    changes: list[ChangeOut] = Field(default_factory=list)


class PreviewOut(BaseModel):
    token: str
    source: str
    source_ref: str
    packs: list[PreviewPackOut]


class LatestErrorOut(BaseModel):
    repo: str
    detail: str


class LatestOut(BaseModel):
    """The newest release of every source repo, checked against what is loaded."""
    previews: list[PreviewOut]
    errors: list[LatestErrorOut]


class CheckIn(BaseModel):
    ref: str = Field(..., max_length=100)
    repo: Optional[str] = Field(None, max_length=200)  # a source; left out = the default repo


class SourceOut(BaseModel):
    repo: str
    default: bool
    added_at: Optional[datetime] = None


class SourceIn(BaseModel):
    repo: str = Field(..., min_length=3, max_length=300)


class LoadIn(BaseModel):
    token: str
    source: Literal["github", "upload"]
    source_ref: str = Field("", max_length=200)
    keys: list[str] = Field(..., min_length=1, max_length=200)


class LibraryPackOut(CreditsOut):
    id: UUID
    key: str
    type: str
    title: str
    summary: str
    version: str
    level: str
    minutes: int
    items: int
    frameworks: list[str]
    tags: list[str]
    active: bool
    source: str
    source_ref: str
    loaded_at: datetime
    loaded_by: Optional[str] = None
    students: int
    attempts: int


class LibraryOut(BaseModel):
    repo: str  # the default source
    sources: list[SourceOut] = []
    can_manage: bool
    packs: list[LibraryPackOut]


class PackActiveIn(BaseModel):
    active: bool


class MyStatsOut(BaseModel):
    tries: int  # finished tries
    best: Optional[int] = None
    latest: Optional[int] = None
    done: bool
    open_attempt_id: Optional[UUID] = None
    # How far the open try is (seen out of total), for the "Continue" row.
    open_seen: int = 0
    open_total: int = 0
    # Last time I touched this pack (any try), for "Recently played".
    last_played_at: Optional[datetime] = None


class LearnPackOut(CreditsOut):
    id: UUID
    key: str
    type: str
    title: str
    summary: str
    version: str
    level: str
    minutes: int
    items: int
    frameworks: list[str]
    tags: list[str]
    # First loaded on this server ("New") and last loaded, a new version too ("Updated").
    added_at: datetime
    updated_at: datetime
    mine: MyStatsOut


class CardOut(BaseModel):
    id: str
    front: str
    back: str
    hint: Optional[str] = None
    image: Optional[str] = None
    image_alt: Optional[str] = None
    frameworks: list[str] = []


class LearnPackDetailOut(LearnPackOut):
    cards: list[CardOut]
    changes: list[ChangeOut] = Field(default_factory=list)


class AttemptOut(BaseModel):
    id: UUID
    pack_id: UUID
    pack_version: str
    # Flash cards: {card_id: "known" | "again"}. PCAP exercises: {question_id:
    # {state, tries, hint, given, points}} (the student's own answers only).
    answers: dict[str, Any]
    total: int
    seen: int
    known: int
    score: int
    done: bool
    started_at: datetime
    finished_at: Optional[datetime] = None


class AttemptUpdateIn(BaseModel):
    answers: dict[str, Literal["known", "again"]] = Field(default_factory=dict)


class ProgressCellOut(BaseModel):
    pack_id: UUID
    tries: int  # finished tries
    started: bool  # any try, finished or not
    best: Optional[int] = None
    latest: Optional[int] = None
    done: bool
    last_at: Optional[datetime] = None


class ProgressRowOut(BaseModel):
    user_id: UUID
    username: str
    avatar_url: Optional[str] = None
    cells: list[ProgressCellOut]


class ProgressPackOut(BaseModel):
    id: UUID
    title: str
    type: str
    items: int


class ProgressOut(BaseModel):
    packs: list[ProgressPackOut]
    students: list[ProgressRowOut]


# ------------------------------------------------------------ PCAP exercises (migration 021)

class FrameOut(BaseModel):
    """One row of the packet list, like Wireshark's top pane."""
    number: int
    time: float  # seconds after the first frame
    source: str
    destination: str
    protocol: str
    length: int
    info: str


class WhereOut(BaseModel):
    """Where an answer is in the capture."""
    frame: Optional[int] = None
    field: Optional[str] = None  # Wireshark field name, like arp.src.hw_mac
    filter: Optional[str] = None  # a display filter that finds it
    offset: Optional[int] = None  # first byte of the field in the frame
    length: Optional[int] = None
    hex: Optional[str] = None  # the whole frame, as hex
    row: Optional[FrameOut] = None


class RevealOut(BaseModel):
    answer: str
    explain: str
    where: WhereOut


class PcapQuestionOut(BaseModel):
    id: str
    ask: str
    kind: Literal["mac", "ip", "number", "text"]
    choices: list[str] = []
    points: int
    state: Literal["open", "right", "wrong"]
    tries_left: int
    has_hint: bool
    hint: Optional[str] = None  # only once asked for (or the question is closed)
    given: list[str] = []
    earned: float
    reveal: Optional[RevealOut] = None  # only when the question is closed


class PcapAttemptOut(BaseModel):
    attempt: AttemptOut
    pack_title: str
    intro: Optional[str] = None
    file_name: str
    frame_count: int
    questions: list[PcapQuestionOut]
    frames: list[FrameOut] = []  # the whole packet list, once every question is closed


class QuestionIn(BaseModel):
    question_id: str = Field(..., max_length=64)


class AnswerIn(QuestionIn):
    answer: str = Field(..., max_length=200)


class AnswerOut(BaseModel):
    right: bool
    message: str
    exercise: PcapAttemptOut


# ------------------------------------------------------------ Network maps (migration 023)

class MapZoneOut(BaseModel):
    id: str
    name: str
    area: list[int]  # [column, row, width, height] on a 12 x 8 grid


class MapDeviceOut(BaseModel):
    id: str
    kind: str
    name: str
    at: Optional[list[int]] = None  # [column, row]; a part not on the map yet has none
    labels: list[str] = []          # addresses printed under it
    you: bool = False
    fixed: bool = True              # build maps: False = a part the student places


class MapQuestionOut(BaseModel):
    id: str
    ask: str
    kind: Literal["ip", "cidr", "number", "text", "device"]
    choices: list[str] = []
    points: int
    state: Literal["open", "right", "wrong"]
    tries_left: int
    has_hint: bool
    hint: Optional[str] = None
    given: list[str] = []           # earlier answers (device answers as names)
    earned: float
    answer: Optional[str] = None    # only when the question is closed
    answer_device: Optional[str] = None  # device answers: its id, to mark it on the map
    explain: Optional[str] = None


class MapGoalOut(BaseModel):
    id: str
    text: str
    points: int
    met: Optional[bool] = None      # None until the first check
    has_hint: bool
    hint: Optional[str] = None
    earned: float


class BoardIn(BaseModel):
    at: dict[str, list[int]] = Field(default_factory=dict)
    links: list[list[str]] = Field(default_factory=list)


class NetmapAttemptOut(BaseModel):
    attempt: AttemptOut
    pack_title: str
    mode: Literal["read", "build"]
    intro: Optional[str] = None
    cols: int
    rows: int
    zones: list[MapZoneOut]
    devices: list[MapDeviceOut]     # read: the whole map. build: fixed devices and parts
    links: list[list[str]] = []     # read: the map's cables. build: the student's cables
    questions: list[MapQuestionOut] = []
    goals: list[MapGoalOut] = []
    checks: int = 0                 # build: checks used
    checks_max: int = 0
    explain: Optional[str] = None   # build: shown when the try is done
    solution: Optional[BoardIn] = None  # build: a working answer, once the try is done


class MapAnswerOut(BaseModel):
    right: bool
    message: str
    exercise: NetmapAttemptOut
