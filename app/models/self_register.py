# app/models/self_register.py
#
# Servers that register themselves (migration 032): the one-time enrollment
# codes dw-register uses, each team's marker, and the services a registered
# box says it runs. No ORM relationships: the code joins explicitly.

from datetime import datetime
from typing import Optional
import uuid

from sqlalchemy import DateTime, ForeignKey, Integer, Text, func, text
from sqlalchemy.dialects.postgresql import INET, UUID
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class EnrollmentCode(Base):
    __tablename__ = "enrollment_codes"
    __table_args__ = {"schema": "forgerange"}

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    # sha256 of the code. The code itself is shown once and never stored.
    code_hash: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    # blue: a team's server. red: a red cell Kali box.
    side: Mapped[str] = mapped_column(Text, nullable=False)
    team_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("forgerange.teams.id", ondelete="CASCADE")
    )
    label: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    uses_left: Mapped[int] = mapped_column(Integer, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    last_used_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))


class TeamMarker(Base):
    __tablename__ = "team_markers"
    __table_args__ = {"schema": "forgerange"}

    team_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("forgerange.teams.id", ondelete="CASCADE"),
        primary_key=True,
    )
    marker: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class AssetService(Base):
    __tablename__ = "asset_services"
    __table_args__ = {"schema": "forgerange"}

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    asset_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("forgerange.range_assets.id", ondelete="CASCADE"),
        nullable=False,
    )
    service: Mapped[str] = mapped_column(Text, nullable=False)
    address: Mapped[str] = mapped_column(INET, nullable=False)
    port: Mapped[int] = mapped_column(Integer, nullable=False)
    proto: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'tcp'"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
