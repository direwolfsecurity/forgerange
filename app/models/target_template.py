# app/models/target_template.py

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Optional, List

from sqlalchemy import Text, DateTime, JSON, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base


class TargetTemplate(Base):
    __tablename__ = "target_templates"
    __table_args__ = {"schema": "forgerange"}

    # ------------------------------------
    # Identity
    # ------------------------------------
    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    name: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text)

    # ------------------------------------
    # Category (dictionary-driven)
    # e.g., "vm", "container", "ics", "sensor", "esp32", "api", etc.
    # ------------------------------------
    category: Mapped[str] = mapped_column(String, nullable=False)

    # ------------------------------------
    # Provisioning reference
    # e.g., Proxmox template name, container base image, PLC type, ESP firmware…
    # ------------------------------------
    base_image_ref: Mapped[Optional[str]] = mapped_column(Text)

    # ------------------------------------
    # Arbitrary default settings blob
    # ------------------------------------
    default_settings: Mapped[dict] = mapped_column(
        JSON,
        default=dict,
        nullable=False,
    )

    # ------------------------------------
    # Multi-tag classification (arrays via JSON)
    # These are TEXT identifiers from dictionary API
    # ------------------------------------
    industry_ids: Mapped[List[str]] = mapped_column(
        JSON,
        default=list,
        nullable=False,
    )

    service_ids: Mapped[List[str]] = mapped_column(
        JSON,
        default=list,
        nullable=False,
    )

    mitre_technique_ids: Mapped[List[str]] = mapped_column(
        JSON,
        default=list,
        nullable=False,
    )

    # ------------------------------------
    # Audit
    # ------------------------------------
    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=datetime.utcnow,
        nullable=False,
    )

    # ------------------------------------
    # Relationship: Template → Instances
    # ------------------------------------
    instances = relationship(
        "TargetInstance",
        back_populates="template",
    )
