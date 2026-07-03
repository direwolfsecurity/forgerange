# app/models/event.py

from datetime import datetime
from typing import List, Optional, TYPE_CHECKING
import uuid

from sqlalchemy import Text, DateTime, Boolean, ForeignKey
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy import Enum as SQLEnum

from .base import Base
from .enums import EventPhase

if TYPE_CHECKING:
    from .experience import Experience

class Event(Base):
    __tablename__ = "events"
    __table_args__ = {"schema": "forgerange"}

    id = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = mapped_column(Text, nullable=False)
    description = mapped_column(Text)

    start_time = mapped_column(DateTime)
    end_time = mapped_column(DateTime)

    phase = mapped_column(SQLEnum(EventPhase, name="event_phase", native_enum=False))

    created_at = mapped_column(DateTime, default=datetime.utcnow, nullable=False)

    mitre_technique_id = mapped_column(UUID(as_uuid=True))
    mitre_tactic_id = mapped_column(UUID(as_uuid=True))

    is_active = mapped_column(Boolean, default=False, nullable=False)

    # Tenant scope: set = single-org event; NULL = platform event.
    org_id = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("forgerange.organizations.id", ondelete="SET NULL"),
        nullable=True,
    )

    # IMPORTANT:
    # Event should ONLY have a relationship to Experience, NOT TargetInstance
    experiences: Mapped[List["Experience"]] = relationship(
        "Experience",
        back_populates="event",
    )
