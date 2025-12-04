# app/models/target.py

from datetime import datetime
from typing import Optional, List
import uuid

from sqlalchemy import Text, DateTime, Numeric, Integer, ForeignKey, ARRAY
from sqlalchemy.dialects.postgresql import UUID, INET
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base

class Target(Base):
    __tablename__ = "targets"
    __table_args__ = {"schema": "forgerange"}

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )

    hostname: Mapped[Optional[str]] = mapped_column(Text)
    ip_address: Mapped[Optional[str]] = mapped_column(INET)
    os: Mapped[Optional[str]] = mapped_column(Text)
    cvss: Mapped[Optional[Numeric]] = mapped_column(Numeric)
    cve: Mapped[Optional[str]] = mapped_column(Text)

    services: Mapped[Optional[List[str]]] = mapped_column(ARRAY(Text))
    difficulty_level: Mapped[int] = mapped_column(Integer, default=1)

    event_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("forgerange.events.id", ondelete="CASCADE"),
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, nullable=False
    )

    mitre_tactic_id: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True))
    mitre_technique_id: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True))

    event = relationship("Event", back_populates="targets", lazy="joined")
    anchors = relationship("Anchor", back_populates="target", lazy="selectin")
