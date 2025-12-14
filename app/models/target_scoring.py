from uuid import uuid4
from sqlalchemy import Column, Integer, Boolean, String, DateTime, ForeignKey
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from sqlalchemy import JSON
from datetime import datetime
from .base import Base


class TargetScoring(Base):
    __tablename__ = "target_scoring"
    __table_args__ = {"schema": "forgerange"}

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)

    target_id = Column(UUID(as_uuid=True), ForeignKey("forgerange.targets.id", ondelete="CASCADE"), unique=True)

    enabled = Column(Boolean, default=True)
    base_points = Column(Integer, default=100)
    first_blood_bonus = Column(Integer, default=50)

    flag_regex = Column(String, nullable=True)
    dynamic_flag_url = Column(String, nullable=True)

    metadata_json = Column(JSON, nullable=True)

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow)

    target = relationship("Target", back_populates="scoring")
