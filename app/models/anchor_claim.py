# app/models/anchor_claim.py
#
# One row per player attempt at an anchor, win or lose (migration 008).
# Append-only: the DB rejects changes except to evidence_record_id and
# emit_error, which are set once after the xAPI statement is sent.

# session_id has no ForeignKey() here on purpose: experience_sessions is owned
# by the runtime stack and has no ORM model; the database enforces the FK.
import uuid
from datetime import datetime, timezone

from sqlalchemy import DateTime, ForeignKey, Text, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class AnchorClaim(Base):
    __tablename__ = "anchor_claims"
    __table_args__ = {"schema": "forgerange"}

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    session_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        nullable=False,
    )
    participant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("forgerange.participants.id", ondelete="CASCADE"),
        nullable=False,
    )
    anchor_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("forgerange.anchors.id", ondelete="RESTRICT"),
    )
    claim_type: Mapped[str] = mapped_column(Text, nullable=False)
    value_text: Mapped[str] = mapped_column(Text, nullable=False)
    value_hash: Mapped[str] = mapped_column(Text, nullable=False)
    proof_text: Mapped[str | None] = mapped_column(Text)
    outcome: Mapped[str] = mapped_column(Text, nullable=False)
    reason: Mapped[str | None] = mapped_column(Text)
    contradiction_session_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
    )
    evidence_record_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("forgerange.evidence_records.id", ondelete="SET NULL"),
    )
    emit_error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
    )
