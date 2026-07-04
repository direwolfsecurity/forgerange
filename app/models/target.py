from uuid import uuid4
from sqlalchemy import (
    Column, String, Text, Boolean, DateTime, Float
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from datetime import datetime
from .base import Base
from sqlalchemy import ForeignKey


class Target(Base):
    __tablename__ = "targets"
    __table_args__ = {"schema": "forgerange"}

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)

    name = Column(String, nullable=False)
    description = Column(Text, nullable=True)
    target_type = Column(String, nullable=False)

    latitude = Column(Float, nullable=True)
    longitude = Column(Float, nullable=True)

    is_active = Column(Boolean, nullable=False, default=True)

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow)
    
    org_id = Column(
        UUID(as_uuid=True),
        ForeignKey("forgerange.organizations.id", ondelete="SET NULL"),
        nullable=True,
    )

    # Relationships
    industries = relationship("TargetIndustry", back_populates="target", cascade="all, delete-orphan")
    services = relationship("TargetService", back_populates="target", cascade="all, delete-orphan")
    cves = relationship("TargetCVE", back_populates="target", cascade="all, delete-orphan")

    proxmox_metadata = relationship("ProxmoxTargetMetadata", uselist=False, back_populates="target", cascade="all, delete-orphan")
    ics_metadata = relationship("ICSTargetMetadata", uselist=False, back_populates="target", cascade="all, delete-orphan")

    #scoring = relationship("TargetScoring", uselist=False, back_populates="target", cascade="all, delete-orphan")
    #mitre = relationship("TargetMITRE", back_populates="target", cascade="all, delete-orphan")
