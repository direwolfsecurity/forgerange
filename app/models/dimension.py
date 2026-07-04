# app/models/dimension.py

from sqlalchemy import Column, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import relationship

from app.models.base import Base


class Dimension(Base):
    __tablename__ = "dimensions"
    __table_args__ = {"schema": "forgerange"}

    key = Column(Text, primary_key=True)
    name = Column(Text, nullable=False)
    description = Column(Text, nullable=False)
    metadata_json = Column(JSONB, nullable=False, default=dict)

    # ------------------------------------------------------------------
    # Relationships (minimal stubs to satisfy existing back_populates)
    # ------------------------------------------------------------------

    sensor_support = relationship(
        "SensorDimensionSupport",
        back_populates="dimension",
        viewonly=True,
    )
