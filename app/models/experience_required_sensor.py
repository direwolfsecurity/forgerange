from sqlalchemy import Column, ForeignKey, Text
from sqlalchemy.dialects.postgresql import UUID

from app.models.base import Base


class ExperienceRequiredSensor(Base):
    __tablename__ = "experience_required_sensors"
    __table_args__ = {"schema": "forgerange"}

    experience_id = Column(
        UUID,
        ForeignKey("forgerange.experiences.id", ondelete="CASCADE"),
        primary_key=True,
    )

    sensor_id = Column(
        UUID,
        ForeignKey("forgerange.sensors.id", ondelete="CASCADE"),
        primary_key=True,
    )

    dimension_key = Column(
        Text,
        ForeignKey("forgerange.dimensions.key", ondelete="SET NULL"),
        primary_key=True,
    )
