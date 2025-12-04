# app/models/team_member.py

from datetime import datetime
from typing import Optional
import uuid

from sqlalchemy import Text, DateTime, ForeignKey, Integer
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base

class TeamMember(Base):
    __tablename__ = "team_members"
    __table_args__ = {"schema": "forgerange"}

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )

    team_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("forgerange.teams.id", ondelete="CASCADE"),
        nullable=False,
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("forgerange.users.id", ondelete="CASCADE"),
        nullable=False,
    )

    team_role_id: Mapped[Optional[int]] = mapped_column(
        Integer,
        ForeignKey("forgerange.team_roles.id", ondelete="SET NULL"),
    )

    joined_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, nullable=False
    )

    team = relationship("Team", back_populates="members", lazy="joined")
    user = relationship("User", back_populates="team_memberships", lazy="joined")
    team_role = relationship("TeamRole", back_populates="members", lazy="selectin")
