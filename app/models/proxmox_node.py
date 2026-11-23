# app/models/proxmox_node.py

from datetime import datetime
from typing import Optional
import uuid

from sqlalchemy import Text, DateTime, Integer, text
from sqlalchemy.dialects.postgresql import UUID, INET
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class ProxmoxNode(Base):
    __tablename__ = "proxmox_nodes"
    __table_args__ = {"schema": "forgerange"}

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )

    name: Mapped[Optional[str]] = mapped_column(Text)
    ip_address: Mapped[str] = mapped_column(INET, nullable=False)
    api_url: Mapped[str] = mapped_column(Text, nullable=False)
    username: Mapped[str] = mapped_column(Text, nullable=False)
    password_encrypted: Mapped[str] = mapped_column(Text, nullable=False)

    # SHA-256 of the node's TLS certificate, as in the Proxmox UI. NULL means
    # unpinned (connections are not verified). Set only via /trust-certificate.
    tls_fingerprint: Mapped[Optional[str]] = mapped_column(Text)

    status: Mapped[Optional[str]] = mapped_column(Text, default="unknown")
    last_checked: Mapped[Optional[datetime]] = mapped_column(DateTime)

    max_concurrent_sessions: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("6")
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, nullable=False
    )
