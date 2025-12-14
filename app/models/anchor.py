# app/models/anchor.py

from datetime import datetime
from typing import Optional
import uuid

from sqlalchemy import Text, DateTime, Integer, Numeric
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class Anchor(Base):
    __tablename__ = "anchors"
    __table_args__ = {"schema": "forgerange"}

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )

    # We REMOVE the legacy target_id because Anchors no longer belong to Targets directly.
    # We will reintroduce proper Experience/Template scoping later.
    name: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text)
    
    # default scoring value
    points: Mapped[int] = mapped_column(Integer, default=100)

    # optional future scoring fields
    cvss_weight: Mapped[Optional[Numeric]] = mapped_column(Numeric)
    mitre_technique_id: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True))
    mitre_tactic_id: Mapped[Optional[str]] = mapped_column(Text)

    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, nullable=False
    )
