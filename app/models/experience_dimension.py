# app/models/experience_dimension.py

from sqlalchemy import Column, ForeignKey
from sqlalchemy.dialects.postgresql import UUID

from app.models.base import Base


class ExperienceDimension(Base):
    __tablename__ = "experience_dimensions"
    __table_args__ = {"schema": "forgerange"}

    experience_id = Column(
        UUID(as_uuid=True),
        ForeignKey("forgerange.experiences.id", ondelete="CASCADE"),
        primary_key=True,
    )

    dimension_key = Column(
        ForeignKey("forgerange.dimensions.key", ondelete="CASCADE"),
        primary_key=True,
    )
