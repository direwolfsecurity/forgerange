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

    # A requirement is (anchor, skill, level): credit at this level needs a
    # session played at this level or higher (the level recorded on the session;
    # see app/services/session_framing.eligible_levels). The old free-text
    # min_instruction_scaffolding / min_environment_ambiguity columns are
    # deprecated (migration 013) and no longer mapped.

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=datetime.utcnow,
    )
