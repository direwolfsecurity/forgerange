# app/models/organization.py

from datetime import datetime
from typing import Optional, List
import uuid

from sqlalchemy import Text, DateTime
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base

class Organization(Base):
    __tablename__ = "organizations"
    __table_args__ = {"schema": "forgerange"}

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )

    name: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text)
    

    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, nullable=False
    )

    teams: Mapped[List["Team"]] = relationship(
        "Team", back_populates="organization", lazy="selectin"
    )

    users: Mapped[List["User"]] = relationship(
        "User", back_populates="organization", lazy="selectin"
    )
