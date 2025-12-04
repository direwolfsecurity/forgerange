# app/models/team_role.py

from typing import Optional, List
from sqlalchemy import Text, Integer
from sqlalchemy.orm import Mapped, mapped_column, relationship
from .base import Base

class TeamRole(Base):
    __tablename__ = "team_roles"
    __table_args__ = {"schema": "forgerange"}

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    name: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text)

    members: Mapped[List["TeamMember"]] = relationship(
        "TeamMember", back_populates="team_role", lazy="selectin"
    )
