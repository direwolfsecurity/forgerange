from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy import ForeignKey, Boolean, Text
import uuid

from .base import Base


class ExperienceFramework(Base):
    __tablename__ = "experience_frameworks"
    __table_args__ = {"schema": "forgerange"}

    experience_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("forgerange.experiences.id", ondelete="CASCADE"),
        primary_key=True,
    )

    framework_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("forgerange.frameworks.id", ondelete="CASCADE"),
        primary_key=True,
    )

    is_primary: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
    )

    notes: Mapped[str | None] = mapped_column(Text)

    # Optional relationships (safe, but not required yet)
    experience = relationship("Experience", back_populates="framework_links")
    framework = relationship(
        "Framework",
        back_populates="experience_links",
)
