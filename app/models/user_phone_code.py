# app/models/user_phone_code.py
#
# A person's optional phone code (2FA) for logging in (migration 043).
# Kept out of User, so the secret is only read where a code is checked.

from datetime import datetime
from typing import List, Optional
import uuid

from sqlalchemy import ARRAY, BigInteger, DateTime, ForeignKey, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class UserPhoneCode(Base):
    __tablename__ = "user_phone_codes"
    __table_args__ = {"schema": "forgerange"}

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("forgerange.users.id", ondelete="CASCADE"), primary_key=True)
    secret_encrypted: Mapped[str] = mapped_column(Text, nullable=False)
    on_since: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    last_step: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    recovery_hashes: Mapped[List[str]] = mapped_column(ARRAY(Text), nullable=False, default=list)
