# app/models/anchor.py

import uuid
from datetime import datetime

from sqlalchemy import Text, Boolean, DateTime, FetchedValue, ForeignKey, Integer
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base


class Anchor(Base):
    __tablename__ = "anchors"
    __table_args__ = {"schema": "forgerange"}

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    experience_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("forgerange.experiences.id", ondelete="CASCADE"),
        nullable=False,
    )

    key: Mapped[str] = mapped_column(Text, nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str | None] = mapped_column(Text)

    enabled: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
    )

    # --- Lineage (migration 006) ---
    # An anchor with awards is immutable; edits go to a copy. The copy points
    # back at the anchor it was made from and takes the next version number,
    # so an award always identifies the exact version that produced it.
    source_anchor_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("forgerange.anchors.id", ondelete="RESTRICT"),
        nullable=True,
    )

    version: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
    )

    # The original at the start of the copy chain; an original is its own
    # root. Set by a database trigger on insert (never by the app) and fixed
    # afterwards. Skill credit is counted per root, so awards on several
    # versions of one anchor are one credit.
    root_anchor_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("forgerange.anchors.id"),
        nullable=False,
        server_default=FetchedValue(),
    )

    # --- Player-facing (migration 008; PROVISIONAL, see
    # docs/anchor_play_slice_plan.md). prompt is what the player sees;
    # description stays author-facing. claim_spec is the author's answer key
    # and must never be returned by a player-facing endpoint.
    prompt: Mapped[str | None] = mapped_column(Text)
    visibility: Mapped[str] = mapped_column(
        Text, nullable=False, default="listed", server_default="listed"
    )
    reveal_reason: Mapped[str | None] = mapped_column(Text)
    claim_type: Mapped[str] = mapped_column(
        Text, nullable=False, default="observed", server_default="observed"
    )
    claim_spec: Mapped[dict] = mapped_column(
        JSONB, nullable=False, default=dict, server_default="{}"
    )

    # --- Truth-layer bindings (ALREADY IN DB) ---

    framework_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("forgerange.frameworks.id", ondelete="SET NULL"),
        nullable=True,
    )

    dimension_key: Mapped[str | None] = mapped_column(
        Text,
        ForeignKey("forgerange.dimensions.key", ondelete="SET NULL"),
        nullable=True,
    )

    assertion_semantics: Mapped[dict] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=datetime.utcnow,
    )
    rules = relationship(
        "AnchorRule",
        backref="anchor",
        cascade="all, delete-orphan",
        lazy="selectin",
    )