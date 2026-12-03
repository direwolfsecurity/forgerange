# app/schemas/classes.py: classes (migration 018). school -> class -> team -> player.

from __future__ import annotations

from datetime import date, datetime
from typing import Literal, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class ClassFields(BaseModel):
    model_config = ConfigDict(extra="forbid")

    @field_validator("name", check_fields=False)
    @classmethod
    def _name(cls, v):
        if v is None:
            return v
        v = v.strip()
        if not v:
            raise ValueError("a class needs a name")
        return v

    @model_validator(mode="after")
    def _dates(self):
        start = getattr(self, "start_date", None)
        end = getattr(self, "end_date", None)
        if start and end and end < start:
            raise ValueError("the end date is before the start date")
        return self


class ClassCreate(ClassFields):
    name: str = Field(max_length=120)
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    notes: str = Field(default="", max_length=2000)
    # Only a platform admin picks the school; everyone else gets their own.
    org_id: Optional[UUID] = None


class ClassUpdate(ClassFields):
    """Send only what changes."""

    name: Optional[str] = Field(default=None, max_length=120)
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    notes: Optional[str] = Field(default=None, max_length=2000)


class PersonOut(BaseModel):
    id: UUID
    username: str
    role: str
    avatar_url: Optional[str] = None


class ClassTeamOut(BaseModel):
    id: UUID
    name: str


ClassWhen = Literal["upcoming", "current", "past", "undated"]


class ClassOut(BaseModel):
    id: UUID
    org_id: UUID
    name: str
    start_date: Optional[date]
    end_date: Optional[date]
    notes: str
    created_at: datetime
    when: ClassWhen
    instructors: list[str]
    student_count: int
    team_count: int
    # Set by the backend: super admin, or an instructor of this class.
    can_manage: bool


class ClassDetailOut(ClassOut):
    instructor_people: list[PersonOut]
    students: list[PersonOut]
    teams: list[ClassTeamOut]


class ClassMembersIn(BaseModel):
    """The class's whole membership: anyone not listed is taken out."""

    model_config = ConfigDict(extra="forbid")

    students: list[UUID] = Field(default_factory=list, max_length=500)
    instructors: list[UUID] = Field(default_factory=list, max_length=50)


class ClassTeamsIn(BaseModel):
    """The class's whole set of teams: teams not listed leave the class."""

    model_config = ConfigDict(extra="forbid")

    team_ids: list[UUID] = Field(default_factory=list, max_length=200)


class CandidateTeamOut(BaseModel):
    id: UUID
    name: str
    class_id: Optional[UUID]
    class_name: Optional[str]


class ClassCandidatesOut(BaseModel):
    """Who and what can be added to a class (same school)."""

    people: list[PersonOut]
    teams: list[CandidateTeamOut]


class MyClassOut(BaseModel):
    id: UUID
    name: str
    start_date: Optional[date]
    end_date: Optional[date]
    when: ClassWhen
    my_role: str
    instructors: list[str]
