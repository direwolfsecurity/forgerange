from uuid import uuid4
from sqlalchemy import Column, String, Integer, Float, DateTime, ForeignKey
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy import ARRAY
from sqlalchemy.orm import relationship
from datetime import datetime
from .base import Base


class ProxmoxTargetMetadata(Base):
    __tablename__ = "proxmox_target_metadata"
    __table_args__ = {"schema": "forgerange"}

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)

    target_id = Column(UUID(as_uuid=True), ForeignKey("forgerange.targets.id", ondelete="CASCADE"), unique=True)
    node_id = Column(UUID(as_uuid=True), ForeignKey("forgerange.proxmox_nodes.id"))

    vm_id = Column(Integer, nullable=True)
    ct_id = Column(Integer, nullable=True)

    os_type = Column(String, nullable=True)
    hostname = Column(String, nullable=True)
    ip_addresses = Column(ARRAY(String), nullable=True)

    tools_status = Column(String, nullable=True)
    tools_version = Column(String, nullable=True)

    cpu_count = Column(Integer, nullable=True)
    ram_mb = Column(Integer, nullable=True)
    disk_gb = Column(Float, nullable=True)

    last_refresh = Column(DateTime, nullable=True)

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow)

    target = relationship("Target", back_populates="proxmox_metadata")
