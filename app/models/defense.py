# app/models/defense.py
#
# Defense events (migration 034): the scored side of a CCDC-style event.
# The service checker runs the rounds; ForgeRange keeps each scored round's
# results for the whole event, plus the white cell's adjustments.

from datetime import datetime
from decimal import Decimal
from typing import Optional
import uuid

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, Numeric, Text, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class EventDefense(Base):
    """One defense event's settings and where it stands (setup, running, paused, ended)."""

    __tablename__ = "event_defense"
    __table_args__ = {"schema": "forgerange"}

    event_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("forgerange.events.id", ondelete="CASCADE"), primary_key=True
    )
    path_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("forgerange.content_paths.id", ondelete="SET NULL")
    )
    round_minutes: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("15"))
    weights: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    board_visible: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    public_key: Mapped[Optional[str]] = mapped_column(Text, unique=True)
    state: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'setup'"))
    first_round: Mapped[Optional[int]] = mapped_column(Integer)
    last_round: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("now()"))


class EventRoundResult(Base):
    """One scored round x team x service, as the checker found it."""

    __tablename__ = "event_round_results"
    __table_args__ = {"schema": "forgerange"}

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    event_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("forgerange.events.id", ondelete="CASCADE"), nullable=False
    )
    round: Mapped[int] = mapped_column(Integer, nullable=False)
    round_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    team_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("forgerange.teams.id", ondelete="SET NULL")
    )
    team_name: Mapped[str] = mapped_column(Text, nullable=False)
    service: Mapped[str] = mapped_column(Text, nullable=False)
    check_name: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    level: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    max_level: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    weight: Mapped[Decimal] = mapped_column(Numeric(8, 2), nullable=False, server_default=text("0"))
    points: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, server_default=text("0"))
    problem: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))


class EventAdjustment(Base):
    """Points the white cell adds or takes away, always with a reason."""

    __tablename__ = "event_adjustments"
    __table_args__ = {"schema": "forgerange"}

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    event_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("forgerange.events.id", ondelete="CASCADE"), nullable=False
    )
    team_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("forgerange.teams.id", ondelete="CASCADE"), nullable=False
    )
    kind: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'white'"))
    points: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("forgerange.users.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("now()"))
