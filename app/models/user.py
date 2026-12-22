# app/models/user.py

from datetime import datetime
from typing import Optional, List
import uuid

from sqlalchemy import Boolean, Text, DateTime, ForeignKey, ARRAY
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy import Enum as SQLEnum

from .base import Base
from .enums import RoleType

class User(Base):
    __tablename__ = "users"
    __table_args__ = {"schema": "forgerange"}

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )

    username: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    email: Mapped[Optional[str]] = mapped_column(Text, unique=True)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)

    role: Mapped[RoleType] = mapped_column(
        SQLEnum(RoleType, name="role_type", native_enum=False),
        nullable=False,
        default=RoleType.player,
    )

    platform_roles: Mapped[List[str]] = mapped_column(
        ARRAY(Text),
        nullable=False,
        default=list,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, nullable=False
    )

    org_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("forgerange.organizations.id", ondelete="SET NULL"),
        nullable=True,
    )

    # Set for a player made from a roster (first login with a setup code) or
    # after an instructor reset. The API refuses almost everything until the
    # player picks a password (app/core/security.py). Migration 016.
    must_change_password: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )

    avatar_variant: Mapped[Optional[str]] = mapped_column(Text)
    avatar_color: Mapped[Optional[str]] = mapped_column(Text)

    # File name of the player's picture in uploads/avatars/ (migration 017).
    avatar_image: Mapped[Optional[str]] = mapped_column(Text)

    # The player's ClassCoin wallet, the same on every resource (migration 039).
    wallet_address: Mapped[Optional[str]] = mapped_column(Text)

    @property
    def avatar_url(self) -> Optional[str]:
        return f"/uploads/avatars/{self.avatar_image}" if self.avatar_image else None

    organization: Mapped["Organization"] = relationship(
        "Organization", back_populates="users", lazy="joined"
    )

    team_memberships: Mapped[List["TeamMember"]] = relationship(
        "TeamMember",
        back_populates="user",
        lazy="selectin",
        cascade="all, delete-orphan",
    )
