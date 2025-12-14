# app/models/experience.py

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Optional, List

from sqlalchemy import Text, DateTime
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy import Enum as SQLEnum

from .base import Base
from .enums import ExperienceMode  # you added this new enum earlier


class Experience(Base):
    __tablename__ = "experiences"
    __table_args__ = {"schema": "forgerange"}

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4
    )

    # Basic descriptors
    name: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text)

    # Mode (learn / practice / assess / compete / sandbox / etc.)
    mode: Mapped[ExperienceMode] = mapped_column(
        SQLEnum(ExperienceMode, name="experience_mode", native_enum=False),
        nullable=False,
    )

    # Optional scheduling
    start_time: Mapped[Optional[datetime]] = mapped_column(DateTime)
    end_time: Mapped[Optional[datetime]] = mapped_column(DateTime)

    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, nullable=False
    )

    # -----------------------------------------------------------------
    # Relationships (MUST match your other files' back_populates)
    # -----------------------------------------------------------------
    participants: Mapped[List["ExperienceParticipant"]] = relationship(
        "ExperienceParticipant",
        back_populates="experience",
        cascade="all, delete-orphan",
        lazy="selectin",
    )

    target_instances: Mapped[List["TargetInstance"]] = relationship(
        "TargetInstance",
        back_populates="experience",
        cascade="all, delete-orphan",
        lazy="selectin",
    )

    assignments: Mapped[List["ExperienceAssignment"]] = relationship(
        "ExperienceAssignment",
        back_populates="experience",
        cascade="all, delete-orphan",
        lazy="selectin",
    )
