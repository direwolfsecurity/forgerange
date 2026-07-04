import uuid
from datetime import datetime
from sqlalchemy import (
    Column, Text, String, ForeignKey, CheckConstraint,
    TIMESTAMP, Float
)
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import relationship
from app.models.base import Base
from app.models.sensor_dimension_support import SensorDimensionSupport


class Sensor(Base):
    __tablename__ = "sensors"
    __table_args__ = {"schema": "forgerange"}

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    key = Column(Text, unique=True, nullable=False)
    type = Column(Text, nullable=False)
    display_name = Column(Text, nullable=False)
    version = Column(Text)

    emits_json = Column(JSONB, nullable=False, default=dict)
    limitations_json = Column(JSONB, nullable=False, default=dict)
    metadata_json = Column(JSONB, nullable=False, default=dict)

    created_at = Column(TIMESTAMP(timezone=True), nullable=False, default=datetime.utcnow)

    dimension_support = relationship(
        "SensorDimensionSupport",
        back_populates="sensor",
        cascade="all, delete-orphan",
    )
