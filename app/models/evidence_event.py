# app/models/evidence_event.py

import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, Text, Enum
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base

class EvidenceEvent(Base):
    __tablename__ = "evidence_events"
    __table_args__ = {"schema": "forgerange"}

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )

    occurred_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, nullable=False
    )

    actor_type: Mapped[str] = mapped_column(
        Enum("user", "team", "system", "sensor", name="evidence_actor_type"),
        nullable=False,
    )

    actor_id: Mapped[Optional[UUID]] = mapped_column(UUID(as_uuid=True))

    verb: Mapped[str] = mapped_column(Text, nullable=False)
    # e.g. attempted, discovered, enumerated, completed

    object_type: Mapped[str] = mapped_column(Text, nullable=False)
    object_id: Mapped[Optional[str]] = mapped_column(Text)

    context_json: Mapped[Optional[str]] = mapped_column(Text)
    result_json: Mapped[Optional[str]] = mapped_column(Text)
    evidence_json: Mapped[Optional[str]] = mapped_column(Text)
