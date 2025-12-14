from uuid import uuid4
from sqlalchemy import Column, String, Integer, DateTime, ForeignKey
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from sqlalchemy import JSON
from datetime import datetime
from .base import Base


class ICSTargetMetadata(Base):
    __tablename__ = "ics_metadata"
    __table_args__ = {"schema": "forgerange"}

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)

    target_id = Column(UUID(as_uuid=True), ForeignKey("forgerange.targets.id", ondelete="CASCADE"), unique=True)

    ics_type = Column(String, nullable=False)
    address = Column(String, nullable=True)
    unit_id = Column(Integer, nullable=True)
    register = Column(Integer, nullable=True)
    data_type = Column(String, nullable=True)

    metadata_json = Column(JSON, nullable=True)

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow)

    target = relationship("Target", back_populates="ics_metadata")
