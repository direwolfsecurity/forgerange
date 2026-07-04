from uuid import uuid4
from sqlalchemy import Column, DateTime, ForeignKey
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from datetime import datetime
from .base import Base


class ProxmoxTargetMetadata(Base):
    """
    Proxmox metadata is now relational via `proxmox_vm_id` -> ProxmoxVM
    (node/VM/CT/os/hostname/tools/resource fields all live on ProxmoxVM),
    not flat columns on this table. This model was previously drifted from
    the live schema (declared columns that no longer exist) and would 500
    the moment it was queried, including via Target's delete-orphan cascade.
    """
    __tablename__ = "proxmox_target_metadata"
    __table_args__ = {"schema": "forgerange"}

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)

    target_id = Column(UUID(as_uuid=True), ForeignKey("forgerange.targets.id", ondelete="CASCADE"), unique=True)
    # No ProxmoxVM model exists yet (proxmox_vms is unmapped) — the live DB
    # enforces `proxmox_target_metadata_vm_fk` at the schema level; this stays
    # a plain column until a ProxmoxVM entity is modeled (future proxmox slice).
    proxmox_vm_id = Column(UUID(as_uuid=True))

    last_refresh = Column(DateTime, nullable=True)

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow)

    target = relationship("Target", back_populates="proxmox_metadata")
