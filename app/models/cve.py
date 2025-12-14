from uuid import uuid4
from sqlalchemy import Column, String, Text, Float, DateTime
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from sqlalchemy import JSON
from datetime import datetime
from .base import Base


class CVE(Base):
    __tablename__ = "cves"
    __table_args__ = {"schema": "forgerange"}

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    cve_id = Column(String, unique=True, nullable=False)

    cvss_score = Column(Float)
    cvss_vector = Column(String, nullable=True)
    summary = Column(Text, nullable=True)

    source_json = Column(JSON, nullable=True)

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow)

    targets = relationship("TargetCVE", back_populates="cve")
