# app/models/objective.py

import uuid
from typing import Optional

from sqlalchemy import Text, Enum
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base

class Objective(Base):
    __tablename__ = "objectives"
    __table_args__ = {"schema": "forgerange"}

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )

    title: Mapped[str] = mapped_column(Text, nullable=False)

    statement: Mapped[str] = mapped_column(Text, nullable=False)
    # Measurable learner outcome

    default_dreyfus_level: Mapped[Optional[str]] = mapped_column(
        Enum(
            "novice",
            "advanced_beginner",
            "competent",
            "proficient",
            "expert",
            name="dreyfus_level",
        )
    )
