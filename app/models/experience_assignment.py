# app/models/experience_assignment.py

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import Text, DateTime, ForeignKey
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base


class ExperienceAssignment(Base):
    __tablename__ = "experience_assignments"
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

    target_instance_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("forgerange.target_instances.id", ondelete="CASCADE"),
        nullable=False,
    )

    permission: Mapped[str] = mapped_column(Text, nullable=False, default="owner")

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=datetime.utcnow, nullable=False
    )

    experience = relationship("Experience", back_populates="assignments")
    participant = relationship("Participant", back_populates="assignments")
    target_instance = relationship("TargetInstance", back_populates="assignments")
