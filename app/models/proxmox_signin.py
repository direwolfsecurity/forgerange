# app/models/proxmox_signin.py
#
# One login for the teams' Proxmox servers (migration 041): what ForgeRange
# keeps for each server it signs students in to, and the one-time codes.

from datetime import datetime
import uuid

from sqlalchemy import DateTime, ForeignKey, Text, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class ProxmoxSignin(Base):
    __tablename__ = "proxmox_signins"
    __table_args__ = {"schema": "forgerange"}

    asset_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("forgerange.range_assets.id", ondelete="CASCADE"), primary_key=True)
    client_id: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    secret_hash: Mapped[str] = mapped_column(Text, nullable=False)
    issuer: Mapped[str] = mapped_column(Text, nullable=False)
    origin: Mapped[str] = mapped_column(Text, nullable=False)
    fingerprint: Mapped[str] = mapped_column(Text, nullable=False)
    signing_key_encrypted: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class ProxmoxSigninCode(Base):
    __tablename__ = "proxmox_signin_codes"
    __table_args__ = {"schema": "forgerange"}

    code_hash: Mapped[str] = mapped_column(Text, primary_key=True)
    asset_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("forgerange.proxmox_signins.asset_id", ondelete="CASCADE"), nullable=False)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("forgerange.users.id", ondelete="CASCADE"), nullable=False)
    nonce: Mapped[str] = mapped_column(Text, nullable=False)
    challenge: Mapped[str] = mapped_column(Text, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
