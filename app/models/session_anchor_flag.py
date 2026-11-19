# app/models/session_anchor_flag.py
#
# The flag issued to one session for one flag anchor (migration 008).
# UNIQUE(flag) means a flag identifies exactly one session.

# session_id has no ForeignKey() here on purpose: experience_sessions is owned
# by the runtime stack and has no ORM model; the database enforces the FK.
import uuid
from datetime import datetime, timezone

from sqlalchemy import DateTime, ForeignKey, Text, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class SessionAnchorFlag(Base):
    __tablename__ = "session_anchor_flags"
    __table_args__ = {"schema": "forgerange"}

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    session_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        nullable=False,
    )
    anchor_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("forgerange.anchors.id", ondelete="RESTRICT"),
        nullable=False,
    )
    flag: Mapped[str] = mapped_column(Text, nullable=False)
    issued_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
    )
