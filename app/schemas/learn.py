# app/schemas/learn.py
#
# Learn (migration 020): the Content library, flash card packs, attempts.

from datetime import datetime
from typing import Literal, Optional
from uuid import UUID

from pydantic import BaseModel, Field


class ReleaseOut(BaseModel):
    ref: str
    label: str
    kind: str


class PreviewPackOut(BaseModel):
    key: str
    title: str
    type: Optional[str] = None
    version: Optional[str] = None
    loaded_version: Optional[str] = None
    loaded_active: Optional[bool] = None
    items: int
    status: Literal["new", "update", "same", "older", "invalid"]
    errors: list[str]
    unknown_refs: list[str]


class PreviewOut(BaseModel):
    token: str
    source: str
    source_ref: str
    packs: list[PreviewPackOut]


class CheckIn(BaseModel):
    ref: str = Field(..., max_length=100)


class LoadIn(BaseModel):
    token: str
    source: Literal["github", "upload"]
    source_ref: str = Field("", max_length=200)
    keys: list[str] = Field(..., min_length=1, max_length=200)


class LibraryPackOut(BaseModel):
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
    repo: str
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


class LearnPackOut(BaseModel):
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


class AttemptOut(BaseModel):
    id: UUID
    pack_id: UUID
    pack_version: str
    answers: dict[str, str]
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
    items: int


class ProgressOut(BaseModel):
    packs: list[ProgressPackOut]
    students: list[ProgressRowOut]
