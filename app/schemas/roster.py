# app/schemas/roster.py — make players from a class roster (aliases only)

from typing import Literal, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class RosterIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # CSV with a header row: alias (required), team, role (player/observer/
    # instructor; default player), class (an existing class's name).
    # Aliases only: no real names.
    csv: str = Field(max_length=200_000)
    # False = preview only (nothing is saved).
    apply: bool = False
    # Multi-org servers, platform admin only: which organization.
    org_id: Optional[UUID] = None


class RosterRowOut(BaseModel):
    line: int
    alias: str
    team: Optional[str]
    role: str
    class_name: Optional[str] = None
    # new: will be / was created. exists: already a login, left alone.
    # error: see message.
    result: Literal["new", "exists", "error"]
    message: Optional[str] = None
    # Shown ONCE, only when apply=true and the login was just created. The
    # player logs in with it and must then choose their own password.
    setup_code: Optional[str] = None


class RosterOut(BaseModel):
    applied: bool
    rows: list[RosterRowOut]
    teams_created: list[str]


class SetupCodeOut(BaseModel):
    username: str
    setup_code: str
