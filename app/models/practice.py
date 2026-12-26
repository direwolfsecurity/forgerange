# app/models/practice.py
#
# Practice labs (migration 025): one student's run of a lab, and the
# xAPI-shaped statements that record what happened.

from datetime import datetime
from typing import Optional
import uuid

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, Text, func, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base

# States a run moves through. A run is "active" until it is stopped or error.
ACTIVE_STATES = ("queued", "starting", "running", "stopping")


class PracticeRun(Base):
    __tablename__ = "practice_runs"
    __table_args__ = {"schema": "forgerange"}

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("forgerange.users.id", ondelete="CASCADE"), nullable=False
    )
    content_pack_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("forgerange.content_packs.id", ondelete="SET NULL")
    )
    pack_key: Mapped[str] = mapped_column(Text, nullable=False)
    pack_version: Mapped[str] = mapped_column(Text, nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    level: Mapped[int] = mapped_column(Integer, nullable=False)
    state: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'queued'"))
    # machines + setup, copied from the pack at Play. Never sent to a browser.
    plan: Mapped[dict] = mapped_column(JSONB, nullable=False)
    # flag id -> this run's flag value. Never sent to a browser.
    flags: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default=text("'{}'"))
    # fact name -> this run's captured value (e.g. a randomized service and port).
    # Mirror of flags: server-side only, never sent to a browser. See 029_practice_run_facts.sql.
    facts: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default=text("'{}'"))
    node_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("forgerange.proxmox_nodes.id", ondelete="SET NULL")
    )
    bridge: Mapped[Optional[str]] = mapped_column(Text)
    # machine id -> Proxmox VMID
    vmids: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default=text("'{}'"))
    progress: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    error: Mapped[Optional[str]] = mapped_column(Text)
    minutes: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("60"))
    extended: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    stop_reason: Mapped[Optional[str]] = mapped_column(Text)
    answers: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default=text("'{}'"))
    score: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    claimed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    ready_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    stopped_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))


class LearningStatement(Base):
    """One thing a student did, shaped like an xAPI statement. The actor is
    the user (their handle, never a real name). sent_at is set once a sender
    has passed it on to the school's LRS."""

    __tablename__ = "learning_statements"
    __table_args__ = {"schema": "forgerange"}

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("forgerange.users.id", ondelete="CASCADE"), nullable=False
    )
    verb: Mapped[str] = mapped_column(Text, nullable=False)
    object_id: Mapped[str] = mapped_column(Text, nullable=False)
    object_name: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    result: Mapped[Optional[dict]] = mapped_column(JSONB)
    context: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default=text("'{}'"))
    practice_run_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("forgerange.practice_runs.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    sent_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))


class PracticeBackupServer(Base):
    """The Proxmox Backup Server that carries the lab templates from one
    practice server to the next (migration 026)."""

    __tablename__ = "practice_backup_servers"
    __table_args__ = {"schema": "forgerange"}

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    server: Mapped[str] = mapped_column(Text, nullable=False)
    port: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("8007"))
    datastore: Mapped[str] = mapped_column(Text, nullable=False)
    username: Mapped[str] = mapped_column(Text, nullable=False)
    secret_encrypted: Mapped[str] = mapped_column(Text, nullable=False)
    fingerprint: Mapped[str] = mapped_column(Text, nullable=False)
    # The login for the teams' sections (migration 044). Null: not made yet.
    teams_username: Mapped[Optional[str]] = mapped_column(Text)
    teams_secret_encrypted: Mapped[Optional[str]] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
