#/app/models/anchor_definition.
"""
DEPRECATED — AnchorDefinition (ForgeRange ≤ v1)

This model is no longer part of the anchor truth layer.
Anchor truth lives in:
- app/models/anchor.py

This file is retained temporarily for:
- migration support
- historical reference
- potential future pedagogical lenses

DO NOT USE FOR AUTHORING OR INSPECTION.
"""

import uuid
from datetime import datetime

from sqlalchemy import Text, DateTime, ForeignKey
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class AnchorDefinition(Base):
    __tablename__ = "anchor_definitions"
    __table_args__ = {"schema": "forgerange"}

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    anchor_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("forgerange.anchors.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )

    difficulty_level: Mapped[str | None] = mapped_column(Text)
    skill_domain: Mapped[str | None] = mapped_column(Text)

    mitre_technique_id: Mapped[str | None] = mapped_column(Text)
    mitre_tactic_id: Mapped[str | None] = mapped_column(Text)

    learning_objective: Mapped[str | None] = mapped_column(Text)
    assessment_notes: Mapped[str | None] = mapped_column(Text)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=datetime.utcnow,
    )
