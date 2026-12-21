# app/models/event_team.py

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Optional, TYPE_CHECKING

from sqlalchemy import Text, Integer, DateTime, ForeignKey
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base

if TYPE_CHECKING:
    from .event import Event
    from .team import Team


class EventTeam(Base):
    __tablename__ = "event_teams"
    __table_args__ = {"schema": "forgerange"}

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )

    event_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("forgerange.events.id", ondelete="CASCADE"),
        nullable=False,
    )
    team_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("forgerange.teams.id", ondelete="CASCADE"),
        nullable=False,
    )

    status: Mapped[str] = mapped_column(Text, nullable=False, default="enrolled")
    # 'blue' defends its company (scored by the checker) or 'red' attacks
    # (scored by what red earns). Default blue.
    side: Mapped[str] = mapped_column(Text, nullable=False, default="blue")
    seed: Mapped[Optional[int]] = mapped_column(Integer)
    bracket_position: Mapped[Optional[int]] = mapped_column(Integer)

    joined_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=datetime.utcnow, nullable=False
    )

    event = relationship("Event", back_populates="team_links")
    team = relationship("Team", back_populates="event_links")
