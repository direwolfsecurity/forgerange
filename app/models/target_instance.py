# app/models/target_instance.py

from __future__ import annotations
from typing import TYPE_CHECKING

import uuid
from datetime import datetime
from typing import Optional, List

from sqlalchemy import (
    Text,
    DateTime,
    Boolean,
    ForeignKey,
    JSON,
)
from sqlalchemy.dialects.postgresql import UUID, INET
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base
if TYPE_CHECKING:
    from app.models.experience_assignment import ExperienceAssignment

class TargetInstance(Base):
    __tablename__ = "target_instances"
    __table_args__ = {"schema": "forgerange"}

    # ------------------------------------------------------
    # Identity
    # ------------------------------------------------------
    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    # ------------------------------------------------------
    # Link to template
    # ------------------------------------------------------
    template_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("forgerange.target_templates.id", ondelete="CASCADE"),
        nullable=False,
    )

    template = relationship("TargetTemplate", back_populates="instances")

    # ------------------------------------------------------
    # Optional binding to an Experience and/or Participant
    # These two fields give us:
    #   - per-user labs
    #   - per-team labs
    #   - shared global instances
    #   - shared experience infrastructure
    # ------------------------------------------------------
    experience_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("forgerange.experiences.id", ondelete="SET NULL"),
        nullable=True,
    )

    participant_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("forgerange.participants.id", ondelete="SET NULL"),
        nullable=True,
    )

    experience = relationship("Experience", back_populates="target_instances")
    participant = relationship("Participant", back_populates="target_instances")

    # ------------------------------------------------------
    # Provisioning + connection info
    # ------------------------------------------------------
    ip_address: Mapped[Optional[str]] = mapped_column(INET)
    hostname: Mapped[Optional[str]] = mapped_column(Text)
    infra_ref: Mapped[Optional[str]] = mapped_column(Text)
    # Examples:
    #   VMID: "proxmox:node2:vmid=103"
    #   PLC ID: "plc://192.168.10.50"
    #   ESP32 ID: "esp32:city/billboard/5"

    # ------------------------------------------------------
    # Lifecycle state
    # ------------------------------------------------------
    state: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="pending",  # pending | provisioning | running | stopped | error | destroyed
    )

    is_persistent: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    reset_policy: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="never",  # never | daily | on-demand | on-experience-end
    )

    last_reset_at: Mapped[Optional[datetime]] = mapped_column(DateTime)

    # ------------------------------------------------------
    # Arbitrary instance-level metadata
    # ------------------------------------------------------
    metadata_json: Mapped[dict] = mapped_column(
        JSON,
        nullable=False,
        default=dict,
    )
    # ------------------------------------------------------
    # Relationship to ExperienceAssignment
    # ------------------------------------------------------
    assignments: Mapped[List["ExperienceAssignment"]] = relationship(
        "ExperienceAssignment",
        back_populates="target_instance",
        cascade="all, delete-orphan",
    )

    # ------------------------------------------------------
    # Audit
    # ------------------------------------------------------
    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=datetime.utcnow,
        nullable=False,
    )

    destroyed_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
