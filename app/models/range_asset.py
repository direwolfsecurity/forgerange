# app/models/range_asset.py
#
# One device in the range inventory (migration 015). Describes a device and
# how to reach it. There is no password field, on purpose.

from datetime import datetime
from typing import Optional
import uuid

from sqlalchemy import DateTime, Integer, Text, func, text
from sqlalchemy.dialects.postgresql import CIDR, INET, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class RangeAsset(Base):
    __tablename__ = "range_assets"
    __table_args__ = {"schema": "forgerange"}

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    name: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    zone: Mapped[str] = mapped_column(Text, nullable=False)
    role: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    platform: Mapped[Optional[str]] = mapped_column(Text)

    # Where you SSH or browse to manage it.
    mgmt_address: Mapped[Optional[str]] = mapped_column(INET)
    # Every other address: [{"address": "...", "vlan": 110, "label": "GREY"}].
    addresses: Mapped[list] = mapped_column(
        JSONB, nullable=False, server_default=text("'[]'::jsonb")
    )
    # Seat Firepowers: the student network behind it (192.168.X.0/24).
    seat_network: Mapped[Optional[str]] = mapped_column(CIDR)

    host: Mapped[Optional[str]] = mapped_column(Text)
    login_user: Mapped[Optional[str]] = mapped_column(Text)
    ssh_alias: Mapped[Optional[str]] = mapped_column(Text)
    build_guide: Mapped[Optional[str]] = mapped_column(Text)
    status: Mapped[str] = mapped_column(
        Text, nullable=False, server_default=text("'planned'")
    )

    # How other tools name this device, for live status later.
    oxidized_name: Mapped[Optional[str]] = mapped_column(Text)
    check_name: Mapped[Optional[str]] = mapped_column(Text)
    greyctl_name: Mapped[Optional[str]] = mapped_column(Text)

    # What the backup server and rangeplay need (migration 031): Oxidized's
    # model and group (the group picks the device login there), and the SSH port.
    oxidized_model: Mapped[Optional[str]] = mapped_column(Text)
    oxidized_group: Mapped[Optional[str]] = mapped_column(Text)
    ssh_port: Mapped[Optional[int]] = mapped_column(Integer)

    # Who added it: hand, import, or the ForgeRange build that made it
    # (core_build, proxmox_server, practice_setup, backup_server), and which one.
    added_by: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'hand'"))
    added_ref: Mapped[Optional[str]] = mapped_column(Text)

    notes: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
