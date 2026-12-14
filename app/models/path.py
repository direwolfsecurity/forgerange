# app/models/path.py
#
# Paths (migration 030): ordered steps with a story, one layer above content
# packs, and the teacher sign-offs that mark a step passed.

from datetime import date, datetime
from typing import Optional
import uuid

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, Text, func, text
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class ContentPath(Base):
    """One path (the company ladder, ...). path_key is the learn repo's id.
    steps and guides are the checked lists from path.json; docs maps each
    Markdown file name to its text."""

    __tablename__ = "content_paths"
    __table_args__ = {"schema": "forgerange"}

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    path_key: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    version: Mapped[str] = mapped_column(Text, nullable=False)
    unit: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'team'"))
    intro_doc: Mapped[Optional[str]] = mapped_column(Text)
    steps: Mapped[list] = mapped_column(JSONB, nullable=False, server_default=text("'[]'"))
    guides: Mapped[list] = mapped_column(JSONB, nullable=False, server_default=text("'[]'"))
    docs: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default=text("'{}'"))
    authors: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False, server_default=text("'{}'"))
    publisher: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    license: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    released: Mapped[Optional[date]] = mapped_column(Date)
    changes: Mapped[list] = mapped_column(JSONB, nullable=False, server_default=text("'[]'"))
    source: Mapped[str] = mapped_column(Text, nullable=False)
    source_ref: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    loaded_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("forgerange.users.id", ondelete="SET NULL")
    )
    loaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class PathSignoff(Base):
    """A teacher marked one step of a path passed, for a team (or one
    student, on a path whose unit is student)."""

    __tablename__ = "path_signoffs"
    __table_args__ = {"schema": "forgerange"}

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    path_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("forgerange.content_paths.id", ondelete="CASCADE"), nullable=False
    )
    step_id: Mapped[str] = mapped_column(Text, nullable=False)
    team_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("forgerange.teams.id", ondelete="CASCADE")
    )
    user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("forgerange.users.id", ondelete="CASCADE")
    )
    note: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    signed_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("forgerange.users.id", ondelete="SET NULL")
    )
    signed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class PathTeamState(Base):
    """A team's place on a path (migration 033): its company network
    (seat 105 = 192.168.105.0/24) and the step the teacher set it to."""

    __tablename__ = "path_team_state"
    __table_args__ = {"schema": "forgerange"}

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    path_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("forgerange.content_paths.id", ondelete="CASCADE"), nullable=False
    )
    team_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("forgerange.teams.id", ondelete="CASCADE"), nullable=False
    )
    seat: Mapped[Optional[int]] = mapped_column(Integer)
    current_step: Mapped[Optional[str]] = mapped_column(Text)
    updated_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("forgerange.users.id", ondelete="SET NULL")
    )
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class PathTaskTick(Base):
    """A build task inside a step (S1, N2...) that a team marked done."""

    __tablename__ = "path_task_ticks"
    __table_args__ = {"schema": "forgerange"}

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    path_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("forgerange.content_paths.id", ondelete="CASCADE"), nullable=False
    )
    team_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("forgerange.teams.id", ondelete="CASCADE"), nullable=False
    )
    step_id: Mapped[str] = mapped_column(Text, nullable=False)
    task_id: Mapped[str] = mapped_column(Text, nullable=False)
    done_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("forgerange.users.id", ondelete="SET NULL")
    )
    done_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
