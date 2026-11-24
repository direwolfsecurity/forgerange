# app/models/experience_participant.py

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import Text, DateTime, ForeignKey
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base


class ExperienceParticipant(Base):
    __tablename__ = "experience_participants"
    __table_args__ = {"schema": "forgerange"}

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )

    experience_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("forgerange.experiences.id", ondelete="CASCADE"),
        nullable=False,
    )

    participant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("forgerange.participants.id", ondelete="CASCADE"),
        nullable=False,
    )

    role: Mapped[str] = mapped_column(Text, nullable=False, default="player")

    joined_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=datetime.utcnow, nullable=False
    )
    left_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    # An instructor may fix the perspective and/or Dreyfus level this participant
    # plays this experience at (migration 013). A session they start then runs at
    # the assignment and records it as assigned.
    assigned_perspective: Mapped[str | None] = mapped_column(Text)
    assigned_level: Mapped[str | None] = mapped_column(Text)
    assigned_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("forgerange.users.id", ondelete="SET NULL")
    )
    assigned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    experience = relationship("Experience", back_populates="participants")
    participant = relationship("Participant", back_populates="experiences")
