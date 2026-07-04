# app/models/anchor_context_requirement.py

import uuid
from datetime import datetime

from sqlalchemy import Text, DateTime, ForeignKey
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class AnchorContextRequirement(Base):
    __tablename__ = "anchor_context_requirements"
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
    )

    skill_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("forgerange.skills.id", ondelete="CASCADE"),
        nullable=False,
    )

    # DB-level CHECK restricts this to the 5 Dreyfus stages; not re-declared
    # as a Python enum here (see app/services/skill_evaluator.py's
    # DREYFUS_ORDER for the canonical list, surfaced to authors via
    # GET /api/dictionaries/dreyfus-levels).
    dreyfus_level: Mapped[str] = mapped_column(Text, nullable=False)

    # Unconstrained at the DB level; compared lexicographically at runtime
    # by app/services/skill_evaluator.py. No controlled vocabulary exists
    # yet (open design item) — authored as free text.
    min_instruction_scaffolding: Mapped[str] = mapped_column(Text, nullable=False)
    min_environment_ambiguity: Mapped[str] = mapped_column(Text, nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=datetime.utcnow,
    )
