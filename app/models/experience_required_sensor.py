from sqlalchemy import Column, ForeignKey, Text
from sqlalchemy.dialects.postgresql import UUID

from app.models.base import Base


class ExperienceRequiredSensor(Base):
    __tablename__ = "experience_required_sensors"

    experience_id = Column(
        UUID,
        ForeignKey("experiences.id", ondelete="CASCADE"),
        primary_key=True,
    )

    sensor_id = Column(
        UUID,
        ForeignKey("sensors.id", ondelete="CASCADE"),
        primary_key=True,
    )

    dimension_key = Column(
        Text,
        ForeignKey("dimensions.key", ondelete="SET NULL"),
        primary_key=True,
    )
