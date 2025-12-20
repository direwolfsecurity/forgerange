# app/models/anchor_rule.py

import uuid
from datetime import datetime

from sqlalchemy import Text, Boolean, DateTime, ForeignKey
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class AnchorRule(Base):
    __tablename__ = "anchor_rules"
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

    match_verb_iri: Mapped[str | None] = mapped_column(Text)
    match_object_iri_prefix: Mapped[str | None] = mapped_column(Text)

    target_instance_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("forgerange.target_instances.id", ondelete="SET NULL"),
    )

    require_target_instance_id: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=datetime.utcnow,
    )
