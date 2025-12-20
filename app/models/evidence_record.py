import uuid
from datetime import datetime

from sqlalchemy import DateTime, Text, ForeignKey
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class EvidenceRecord(Base):
    __tablename__ = "evidence_records"
    __table_args__ = {"schema": "forgerange"}

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    participant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("forgerange.participants.id", ondelete="CASCADE"),
        nullable=False,
    )

    experience_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("forgerange.experiences.id", ondelete="CASCADE"),
        nullable=False,
    )

    target_instance_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("forgerange.target_instances.id", ondelete="SET NULL"),
    )

    experience_assignment_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("forgerange.experience_assignments.id", ondelete="SET NULL"),
    )

    lrs_statement_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        nullable=False,
        unique=True,
    )

    verb_iri: Mapped[str] = mapped_column(Text, nullable=False)
    object_iri: Mapped[str] = mapped_column(Text, nullable=False)

    statement_timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )

    lrs_stored_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )

    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=datetime.utcnow,
    )

    raw_statement: Mapped[dict] = mapped_column(JSONB, nullable=False)

    source: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="forgerange",
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=datetime.utcnow,
    )
