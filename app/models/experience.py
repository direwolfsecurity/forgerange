# app/models/experience.py

from __future__ import annotations

import uuid
from datetime import datetime
from sqlalchemy.sql import func

from typing import Optional, List

from sqlalchemy import Text, DateTime
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy import Enum as SQLEnum

from .base import Base
from .enums import ExperienceMode  # you added this new enum earlier
from sqlalchemy import ForeignKey
from .experience_framework import ExperienceFramework
from typing import TYPE_CHECKING
from sqlalchemy.dialects.postgresql import JSONB

if TYPE_CHECKING:
    from .framework import Framework
    from .experience_participant import ExperienceParticipant
    from .target_instance import TargetInstance
    from .experience_assignment import ExperienceAssignment

class Experience(Base):
    __tablename__ = "experiences"
    __table_args__ = {"schema": "forgerange"}

    id: Mapped[uuid.UUID] = mapped_column(
    UUID(as_uuid=True),
    primary_key=True,
    default=uuid.uuid4
)

    # 🔑 REQUIRED: owning organization
    org_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("forgerange.organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
  


    # Basic descriptors
    name: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text)

    # Mode (learn / practice / assess / compete / sandbox / etc.)
    mode: Mapped[ExperienceMode] = mapped_column(
        "type",  # maps to existing DB column
        SQLEnum(
            ExperienceMode,
            name="experiences_type_check",
            native_enum=False,
        ),
        nullable=False,
    )
    metadata_json = mapped_column(JSONB, nullable=False, default=dict)

    # Optional scheduling
    start_time: Mapped[Optional[datetime]] = mapped_column(DateTime)
    end_time: Mapped[Optional[datetime]] = mapped_column(DateTime)

    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, nullable=False
    )
    # -----------------------------------------------------------------
    # Lifecycle (cached current state)
    # -----------------------------------------------------------------
    lifecycle_state: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="draft",
    )

    from sqlalchemy.sql import func

    lifecycle_updated_at: Mapped[datetime] = mapped_column(
        "updated_at",
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )



   # -----------------------------------------------------------------
# Relationships (MUST match your other files' back_populates)
# -----------------------------------------------------------------

    participants: Mapped[List["ExperienceParticipant"]] = relationship(
        "ExperienceParticipant",
        back_populates="experience",
        cascade="all, delete-orphan",
        lazy="selectin",
    )

    target_instances: Mapped[List["TargetInstance"]] = relationship(
        "TargetInstance",
        back_populates="experience",
        cascade="all, delete-orphan",
        lazy="selectin",
    )

    assignments: Mapped[List["ExperienceAssignment"]] = relationship(
        "ExperienceAssignment",
        back_populates="experience",
        cascade="all, delete-orphan",
        lazy="selectin",
    )

    # Canonical join objects (authoritative for writes)
    framework_links: Mapped[List["ExperienceFramework"]] = relationship(
        "ExperienceFramework",
        back_populates="experience",
        cascade="all, delete-orphan",
        lazy="selectin",
    )

    # Read-only convenience accessor (Framework metadata only)
    frameworks: Mapped[List["Framework"]] = relationship(
        "Framework",
        secondary="forgerange.experience_frameworks",
        viewonly=True,
        lazy="selectin",
    )

    # 🔑 AUTHORITATIVE READ BINDING FOR SCHEMAS
    @property
    def framework_bindings(self):
        return self.framework_links

