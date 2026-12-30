# app/models/objective.py
#
# Event objectives (migration 040): what a player proves by typing an answer,
# the flag values each one has had, and every answer anyone typed.

from datetime import datetime
from decimal import Decimal
from typing import Optional
import uuid

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, Numeric, Text, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class EventObjective(Base):
    """kind 'flag': its value is in event_objective_flags. kind 'fixed': any of `answers`.
    kind 'blue': a question for every blue team (app/services/blue_questions.py)."""

    __tablename__ = "event_objectives"
    __table_args__ = {"schema": "forgerange"}

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    event_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("forgerange.events.id", ondelete="CASCADE"), nullable=False
    )
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    question: Mapped[str] = mapped_column(Text, nullable=False)
    # The blue team whose box it is on. None = nobody's: no blue team loses.
    team_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("forgerange.teams.id", ondelete="CASCADE")
    )
    box: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    points: Mapped[Decimal] = mapped_column(Numeric(8, 2), nullable=False)
    answers: Mapped[list] = mapped_column(JSONB, nullable=False, server_default=text("'[]'::jsonb"))
    # Migration 047, kind 'blue': {team id: [answers]} where they differ per team, and
    # when the right answers last changed (only wrong tries after it count).
    team_answers: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    answers_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    # May players see it in their list? They can always submit a flag they found.
    shown: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("now()"))
    # Migration 045: the box the flag helper writes it to. All null = put there by hand.
    asset_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("forgerange.range_assets.id", ondelete="SET NULL")
    )
    vmid: Mapped[Optional[int]] = mapped_column(Integer)
    place: Mapped[Optional[str]] = mapped_column(Text)
    rotate_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    # Migration 046: a flag on a registered box has that box as asset_id and no vmid.
    # box_ref: which registered box this one is, as the helper read it (added_ref in the inventory).
    box_ref: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    # What the helper found last: '' (nothing yet), ok, off, gone, no_agent, failed.
    box_state: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    box_detail: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    box_checked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    # The box's own last report, when it fetched the flag itself ('' = all well).
    self_checked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    self_detail: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))


class EventObjectiveFlag(Base):
    """One value of a flag objective. good_until None = the current one, or the
    next one while it is waiting to be put on the box."""

    __tablename__ = "event_objective_flags"
    __table_args__ = {"schema": "forgerange"}

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    objective_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("forgerange.event_objectives.id", ondelete="CASCADE"), nullable=False
    )
    value: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    made_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("now()"))
    good_until: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    placed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    waiting: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))


class FlagHelper(Base):
    """The program on a team's Proxmox server that writes the flags. Its key is only kept as a hash."""

    __tablename__ = "flag_helpers"
    __table_args__ = {"schema": "forgerange"}

    asset_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("forgerange.range_assets.id", ondelete="CASCADE"), primary_key=True
    )
    token_hash: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    installed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()"))
    last_seen: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    guests: Mapped[list] = mapped_column(JSONB, nullable=False, server_default=text("'[]'::jsonb"))


class BoxKey(Base):
    """A registered box's own key, for fetching its flags (dw-flags). Only kept as a hash."""

    __tablename__ = "box_keys"
    __table_args__ = {"schema": "forgerange"}

    asset_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("forgerange.range_assets.id", ondelete="CASCADE"), primary_key=True
    )
    # None: the white cell took it back.
    token_hash: Mapped[Optional[str]] = mapped_column(Text, unique=True)
    made_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("now()"))
    last_seen: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    # Until then the box may get a new key without showing the old one.
    open_until: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))


class EventFlagAlert(Base):
    """A flag that was deleted or changed on its box. Repeats soon after are counted here too."""

    __tablename__ = "event_flag_alerts"
    __table_args__ = {"schema": "forgerange"}

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    event_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("forgerange.events.id", ondelete="CASCADE"), nullable=False
    )
    objective_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("forgerange.event_objectives.id", ondelete="CASCADE"), nullable=False
    )
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    first_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("now()"))
    last_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("now()"))
    times: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("1"))


class EventSubmission(Base):
    """One answer someone typed, right or wrong. Names are copied so the log outlives accounts."""

    __tablename__ = "event_submissions"
    __table_args__ = {"schema": "forgerange"}

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    event_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("forgerange.events.id", ondelete="CASCADE"), nullable=False
    )
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("now()"))
    team_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("forgerange.teams.id", ondelete="SET NULL")
    )
    team_name: Mapped[str] = mapped_column(Text, nullable=False)
    user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("forgerange.users.id", ondelete="SET NULL")
    )
    username: Mapped[str] = mapped_column(Text, nullable=False)
    address: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    typed: Mapped[str] = mapped_column(Text, nullable=False)
    outcome: Mapped[str] = mapped_column(Text, nullable=False)
    objective_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("forgerange.event_objectives.id", ondelete="SET NULL")
    )
    flag_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("forgerange.event_objective_flags.id", ondelete="SET NULL")
    )
    place: Mapped[Optional[int]] = mapped_column(Integer)
    points: Mapped[Decimal] = mapped_column(Numeric(8, 2), nullable=False, server_default=text("0"))
