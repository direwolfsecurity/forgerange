from sqlalchemy import Column, String, Text, DateTime
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
import uuid

from .base import Base


class Framework(Base):
    __tablename__ = "frameworks"
    __table_args__ = {"schema": "forgerange"}

    # ------------------------------------------------------------------
    # Identity
    # ------------------------------------------------------------------
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    key = Column(String, unique=True, nullable=False)

    # ------------------------------------------------------------------
    # Descriptors
    # ------------------------------------------------------------------
    name = Column(String, nullable=False)
    type = Column(String, nullable=False)        # mitre / pps / research / etc.
    version = Column(String)                     # nullable
    description = Column(Text)

    # ------------------------------------------------------------------
    # Provenance
    # ------------------------------------------------------------------
    source_uri = Column(Text)
    metadata_json = Column(
        JSONB,
        nullable=False,
        default=dict,
        server_default="{}",
    )

    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    # ------------------------------------------------------------------
    # Relationships
    # ------------------------------------------------------------------
    experience_links = relationship(
        "ExperienceFramework",
        back_populates="framework",
        cascade="all, delete-orphan",
    )
