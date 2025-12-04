# app/models/event.py

from datetime import datetime
from typing import Optional
import uuid

from sqlalchemy import Text, DateTime, Boolean, ForeignKey
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy import Enum as SQLEnum

from .base import Base
from .enums import EventPhase

class Event(Base):
    __tablename__ = "events"
    __table_args__ = {"schema": "forgerange"}

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )

    name: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text)

    start_time: Mapped[Optional[datetime]] = mapped_column(DateTime)
    end_time: Mapped[Optional[datetime]] = mapped_column(DateTime)

    phase: Mapped[Optional[EventPhase]] = mapped_column(
        SQLEnum(EventPhase, name="event_phase", native_enum=False)
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, nullable=False
    )

    mitre_technique_id: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True))
    mitre_tactic_id: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True))

    is_active: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    targets = relationship("Target", back_populates="event", lazy="selectin")
