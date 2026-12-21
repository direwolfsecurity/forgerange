# app/models/proxmox_node.py

from datetime import datetime
from typing import Optional
import uuid

from sqlalchemy import Boolean, Text, DateTime, Integer, text
from sqlalchemy.dialects.postgresql import INET, JSONB, UUID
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

    # What the server is for (migration 027): practice, infrastructure, red, blue.
    # practice_labs is kept equal to (role == "practice") by the API.
    role: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'infrastructure'"))

    # Practice labs (migration 025). A practice server keeps its labs on
    # bridges vmbr<first> .. vmbr<first+count-1>, all in one pool.
    practice_labs: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    practice_pool: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'practice'"))
    practice_bridge_first: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("1001"))
    practice_bridge_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("20"))
    practice_max_labs: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("7"))
    practice_max_starting: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("2"))
    # The lab sensor's last "dw-sensor status" (migration 038). None: no sensor seen.
    sensor_status: Mapped[Optional[dict]] = mapped_column(JSONB)
    sensor_checked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))

    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, nullable=False
    )
