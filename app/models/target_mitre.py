from uuid import uuid4
from sqlalchemy import Column, String, Text, DateTime, ForeignKey
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from datetime import datetime
from .base import Base


class TargetMITRE(Base):
    __tablename__ = "target_mitre"
    __table_args__ = {"schema": "forgerange"}

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)

    target_id = Column(UUID(as_uuid=True), ForeignKey("forgerange.targets.id", ondelete="CASCADE"), nullable=False)

    tactic_id = Column(String, nullable=False)
    technique_id = Column(String, nullable=False)
    subtechnique_id = Column(String, nullable=True)

    notes = Column(Text, nullable=True)

    created_at = Column(DateTime, default=datetime.utcnow)

    target = relationship("Target", back_populates="mitre")
