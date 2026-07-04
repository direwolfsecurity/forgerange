from uuid import uuid4
from sqlalchemy import Column, ForeignKey
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from .base import Base


class TargetIndustry(Base):
    __tablename__ = "target_industries"
    __table_args__ = {"schema": "forgerange"}

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)

    target_id = Column(UUID(as_uuid=True), ForeignKey("forgerange.targets.id", ondelete="CASCADE"), nullable=False)
    industry_id = Column(UUID(as_uuid=True), ForeignKey("forgerange.industries.id", ondelete="CASCADE"), nullable=False)

    target = relationship("Target", back_populates="industries")
    industry = relationship("Industry", back_populates="targets")
