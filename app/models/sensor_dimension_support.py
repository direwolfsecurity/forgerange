# app/models/sensor_dimension_support.py

from sqlalchemy import Column, ForeignKey, Text, Float
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import relationship

from app.models.base import Base


class SensorDimensionSupport(Base):
    __tablename__ = "sensor_dimension_support"
    __table_args__ = {"schema": "forgerange"}

    sensor_id = Column(
        UUID,
        ForeignKey("forgerange.sensors.id", ondelete="CASCADE"),
        primary_key=True,
    )

    dimension_key = Column(
        Text,
        ForeignKey("forgerange.dimensions.key", ondelete="CASCADE"),
        primary_key=True,
    )

    role = Column(Text, nullable=False)
    confidence_ceiling = Column(Float, nullable=False)

    # In DB it's jsonb; model it as JSONB, not Text
    assumptions_json = Column(JSONB, nullable=False, default=dict)

    # Relationships (THIS is what your error is missing)
    sensor = relationship("Sensor", back_populates="dimension_support")
    dimension = relationship("Dimension", back_populates="sensor_support")
