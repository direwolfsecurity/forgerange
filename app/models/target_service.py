from uuid import uuid4
from sqlalchemy import Column, Integer, DateTime, ForeignKey
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from datetime import datetime
from sqlalchemy import JSON
from .base import Base


class TargetService(Base):
    __tablename__ = "target_services"
    __table_args__ = {"schema": "forgerange"}

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)

    target_id = Column(UUID(as_uuid=True), ForeignKey("forgerange.targets.id", ondelete="CASCADE"), nullable=False)
    service_id = Column(UUID(as_uuid=True), ForeignKey("forgerange.services.id"), nullable=False)

    port = Column(Integer, nullable=True)
    metadata_json = Column(JSON, nullable=True)

    created_at = Column(DateTime, default=datetime.utcnow)

    target = relationship("Target", back_populates="services")
    service = relationship("Service", back_populates="targets")
