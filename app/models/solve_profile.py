# app/models/solve_profile.py
#
# Solve profiles (migration 038): what a sensor saw while something was
# played. They describe how a lab was solved and never change a score.

from datetime import datetime
from typing import Optional
import uuid

from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, Integer, Text, func, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base

PRACTICE_RUN = "practice_run"


class SolveProfile(Base):
    __tablename__ = "solve_profiles"
    __table_args__ = {"schema": "forgerange"}

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    subject_kind: Mapped[str] = mapped_column(Text, nullable=False)
    subject_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("forgerange.users.id", ondelete="CASCADE")
    )
    node_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("forgerange.proxmox_nodes.id", ondelete="SET NULL")
    )
    iface: Mapped[Optional[str]] = mapped_column(Text)
    window_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    window_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    state: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'waiting'"))
    descriptors: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default=text("'{}'"))
    alerts: Mapped[list] = mapped_column(JSONB, nullable=False, server_default=text("'[]'"))
    contradiction: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    capture_path: Mapped[Optional[str]] = mapped_column(Text)
    capture_bytes: Mapped[Optional[int]] = mapped_column(BigInteger)
    capture_truncated: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    tries: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    error: Mapped[Optional[str]] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    computed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
