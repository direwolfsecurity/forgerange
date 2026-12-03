# app/models/framework_catalog.py
#
# MITRE catalogs (migration 019): the items of each framework, how they
# link, and the log of syncs. Filled by app/services/frameworks/.

from datetime import datetime
from typing import Optional
import uuid

from sqlalchemy import Boolean, DateTime, ForeignKey, Text, func, text
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class FrameworkItem(Base):
    """One technique, tactic, mitigation, weakness ... by MITRE's own ID."""

    __tablename__ = "framework_items"
    __table_args__ = {"schema": "forgerange"}

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    framework_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("forgerange.frameworks.id", ondelete="CASCADE"), nullable=False
    )
    external_id: Mapped[str] = mapped_column(Text, nullable=False)
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    url: Mapped[Optional[str]] = mapped_column(Text)
    parent_external_id: Mapped[Optional[str]] = mapped_column(Text)
    platforms: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False, server_default=text("'{}'"))
    domains: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False, server_default=text("'{}'"))
    deprecated: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    revoked: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    in_latest: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    extra: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default=text("'{}'"))
    fingerprint: Mapped[str] = mapped_column(Text, nullable=False)
    first_version: Mapped[Optional[str]] = mapped_column(Text)
    last_version: Mapped[Optional[str]] = mapped_column(Text)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class FrameworkLink(Base):
    """from_external_id --kind--> to_ref ("attack:T1046"). Rebuilt each sync."""

    __tablename__ = "framework_links"
    __table_args__ = {"schema": "forgerange"}

    framework_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("forgerange.frameworks.id", ondelete="CASCADE"),
        primary_key=True,
    )
    from_external_id: Mapped[str] = mapped_column(Text, primary_key=True)
    kind: Mapped[str] = mapped_column(Text, primary_key=True)
    to_ref: Mapped[str] = mapped_column(Text, primary_key=True)
    note: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))


class FrameworkSync(Base):
    """One check (and maybe apply) of a catalog."""

    __tablename__ = "framework_syncs"
    __table_args__ = {"schema": "forgerange"}

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    framework_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("forgerange.frameworks.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("forgerange.users.id", ondelete="SET NULL")
    )
    source: Mapped[str] = mapped_column(Text, nullable=False)
    source_detail: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    version: Mapped[Optional[str]] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text, nullable=False)
    summary: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default=text("'{}'"))
    error: Mapped[Optional[str]] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    applied_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
