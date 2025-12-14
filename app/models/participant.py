# app/models/participant.py

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Optional, List

from sqlalchemy import Text, DateTime, ForeignKey
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base


class Participant(Base):
    __tablename__ = "participants"
    __table_args__ = {"schema": "forgerange"}

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )

    type: Mapped[str] = mapped_column(
        Text, nullable=False
    )  # user / team / org-npc

    user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("forgerange.users.id", ondelete="SET NULL"),
        nullable=True,
    )
    team_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("forgerange.teams.id", ondelete="SET NULL"),
        nullable=True,
    )
    org_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("forgerange.organizations.id", ondelete="SET NULL"),
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=datetime.utcnow, nullable=False
    )

    # Local relationships
    experiences: Mapped[List["ExperienceParticipant"]] = relationship(
        "ExperienceParticipant",
        back_populates="participant",
        cascade="all, delete-orphan",
    )

    target_instances: Mapped[List["TargetInstance"]] = relationship(
        "TargetInstance",
        back_populates="participant",
        cascade="all, delete-orphan",
    )

    assignments: Mapped[List["ExperienceAssignment"]] = relationship(
        "ExperienceAssignment",
        back_populates="participant",
        cascade="all, delete-orphan",
    )
