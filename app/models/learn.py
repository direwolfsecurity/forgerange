# app/models/learn.py
#
# Learn (migration 020): content packs loaded from the learn repo, the
# framework items they teach, and every student attempt.

from datetime import date, datetime
from typing import Optional
import uuid

from sqlalchemy import BigInteger, Boolean, Date, DateTime, ForeignKey, Integer, Text, func, text
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class ContentPack(Base):
    """One pack (a deck of flash cards, or a PCAP exercise). pack_key is the learn repo's id."""

    __tablename__ = "content_packs"
    __table_args__ = {"schema": "forgerange"}

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    pack_key: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    type: Mapped[str] = mapped_column(Text, nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    version: Mapped[str] = mapped_column(Text, nullable=False)
    level: Mapped[str] = mapped_column(Text, nullable=False)
    minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    language: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'en'"))
    frameworks: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False, server_default=text("'{}'"))
    tags: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False, server_default=text("'{}'"))
    authors: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False, server_default=text("'{}'"))
    # Who puts it out and when (migration 022). Empty for packs loaded before.
    publisher: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    license: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    released: Mapped[Optional[date]] = mapped_column(Date)
    changes: Mapped[list] = mapped_column(JSONB, nullable=False, server_default=text("'[]'"))
    items: Mapped[list] = mapped_column(JSONB, nullable=False, server_default=text("'[]'"))
    # pcap packs (migration 021): scenario, options, intro. Empty for flash cards.
    settings: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default=text("'{}'"))
    item_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    source: Mapped[str] = mapped_column(Text, nullable=False)
    source_ref: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    loaded_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("forgerange.users.id", ondelete="SET NULL")
    )
    loaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class ContentPackFramework(Base):
    """A framework item ("attack:T1046") a pack, or one card (card_id), teaches."""

    __tablename__ = "content_pack_frameworks"
    __table_args__ = {"schema": "forgerange"}

    content_pack_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("forgerange.content_packs.id", ondelete="CASCADE"), primary_key=True
    )
    ref: Mapped[str] = mapped_column(Text, primary_key=True)
    card_id: Mapped[str] = mapped_column(Text, primary_key=True, server_default=text("''"))


class LearnAttempt(Base):
    """One try at a pack. Every try is kept."""

    __tablename__ = "learn_attempts"
    __table_args__ = {"schema": "forgerange"}

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    content_pack_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("forgerange.content_packs.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("forgerange.users.id", ondelete="CASCADE"), nullable=False
    )
    pack_version: Mapped[str] = mapped_column(Text, nullable=False)
    answers: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default=text("'{}'"))
    total: Mapped[int] = mapped_column(Integer, nullable=False)
    seen: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    known: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    score: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    done: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    # pcap tries (migration 021): the secret seed the capture is made from,
    # and the scenario version that made it ("arp@1"). NULL for flash cards.
    seed: Mapped[Optional[int]] = mapped_column(BigInteger)
    generator: Mapped[Optional[str]] = mapped_column(Text)


class LearnSource(Base):
    """A GitHub repo the Content library can load packs from (migration 023),
    besides the server's default one (FORGERANGE_LEARN_REPO)."""

    __tablename__ = "learn_sources"
    __table_args__ = {"schema": "forgerange"}

    repo: Mapped[str] = mapped_column(Text, primary_key=True)
    added_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("forgerange.users.id", ondelete="SET NULL")
    )
    added_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
