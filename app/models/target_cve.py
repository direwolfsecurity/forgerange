from uuid import uuid4
from sqlalchemy import Column, Text, DateTime, ForeignKey
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from datetime import datetime
from .base import Base


class TargetCVE(Base):
    __tablename__ = "target_cves"
    __table_args__ = {"schema": "forgerange"}

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)

    target_id = Column(UUID(as_uuid=True), ForeignKey("forgerange.targets.id", ondelete="CASCADE"), nullable=False)
    cve_id = Column(UUID(as_uuid=True), ForeignKey("forgerange.cves.id", ondelete="CASCADE"), nullable=False)

    notes = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    target = relationship("Target", back_populates="cves")
    cve = relationship("CVE", back_populates="targets")
