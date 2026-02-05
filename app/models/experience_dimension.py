# app/models/experience_dimension.py

from sqlalchemy import Column, ForeignKey
from sqlalchemy.dialects.postgresql import UUID

from app.models.base import Base


class ExperienceDimension(Base):
    __tablename__ = "experience_dimensions"

    experience_id = Column(
        UUID(as_uuid=True),
        ForeignKey("experiences.id", ondelete="CASCADE"),
        primary_key=True,
    )

    dimension_key = Column(
        ForeignKey("dimensions.key", ondelete="CASCADE"),
        primary_key=True,
    )
