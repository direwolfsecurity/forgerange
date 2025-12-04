# app/models/xapi_profile.py

from datetime import datetime
from typing import Optional, List
import uuid

from sqlalchemy import Text, DateTime
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base

class XapiProfile(Base):
    __tablename__ = "xapi_profile"
    __table_args__ = {"schema": "public"}

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    name: Mapped[str] = mapped_column(Text, nullable=False)
    version: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[Optional[str]] = mapped_column(Text, default="active")

    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, nullable=False
    )

    activities: Mapped[List["XapiActivity"]] = relationship(
        "XapiActivity",
        back_populates="profile",
        lazy="selectin",
    )

    extensions: Mapped[List["XapiExtension"]] = relationship(
        "XapiExtension",
        back_populates="profile",
        lazy="selectin",
    )

    verbs: Mapped[List["XapiVerb"]] = relationship(
        "XapiVerb",
        back_populates="profile",
        lazy="selectin",
    )
