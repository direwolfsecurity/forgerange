# app/models/base_models.py

from __future__ import annotations

from datetime import datetime
from typing import Optional, List
import uuid
import enum

from sqlalchemy import (
    Text,
    Integer,
    DateTime,
    Boolean,
    ForeignKey,
    Numeric,
    ARRAY,
    Enum as SQLEnum,
)
from sqlalchemy.dialects.postgresql import UUID, INET
from sqlalchemy.orm import relationship, Mapped, mapped_column, declarative_base

Base = declarative_base()

# ============================================================
# ENUMS (Python side only, aligned with your check constraints)
# ============================================================


class RoleType(enum.Enum):
    admin = "admin"
    instructor = "instructor"
    player = "player"
    observer = "observer"


class EventPhase(enum.Enum):
    PreReg = "PreReg"
    Reg = "Reg"
    Prep = "Prep"
    Active = "Active"
    Pause = "Pause"
    Reporting = "Reporting"
    Archive = "Archive"


# ============================================================
# CORE GAME TABLES (forgerange schema)
# ============================================================


class Team(Base):
    __tablename__ = "teams"
    __table_args__ = {"schema": "forgerange"}

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    name: Mapped[str] = mapped_column(Text, nullable=False)
    org: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, nullable=False
    )

    # One team -> many users
    users = relationship("User", back_populates="team", lazy="selectin")

    # We are NOT wiring events_log / captures yet to avoid complexity;
    # we can add those later once needed.


class User(Base):
    __tablename__ = "users"
    __table_args__ = {"schema": "forgerange"}

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )

    username: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    email: Mapped[Optional[str]] = mapped_column(Text, nullable=True, unique=True)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)

    # DB column is TEXT with a check constraint; we map it to a Python Enum
    role: Mapped[RoleType] = mapped_column(
        SQLEnum(RoleType, name="role_type", native_enum=False),
        nullable=False,
        default=RoleType.player,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, nullable=False
    )

    team_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("forgerange.teams.id", ondelete="SET NULL"),
        nullable=True,
    )

    team = relationship("Team", back_populates="users", lazy="joined")


class Event(Base):
    __tablename__ = "events"
    __table_args__ = {"schema": "forgerange"}

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )

    name: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    start_time: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    end_time: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    # DB column is TEXT with phase_check; map to EventPhase Enum
    phase: Mapped[Optional[EventPhase]] = mapped_column(
        SQLEnum(EventPhase, name="event_phase", native_enum=False), nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, nullable=False
    )

    mitre_technique_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), nullable=True
    )
    mitre_tactic_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), nullable=True
    )

    is_active: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    targets = relationship("Target", back_populates="event", lazy="selectin")


class Target(Base):
    __tablename__ = "targets"
    __table_args__ = {"schema": "forgerange"}

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )

    hostname: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    ip_address: Mapped[Optional[str]] = mapped_column(INET, nullable=True)
    os: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    cvss: Mapped[Optional[Numeric]] = mapped_column(Numeric, nullable=True)
    cve: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    services: Mapped[Optional[List[str]]] = mapped_column(
        ARRAY(Text), nullable=True
    )  # text[] in DB
    difficulty_level: Mapped[int] = mapped_column(Integer, default=1, nullable=False)

    event_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("forgerange.events.id", ondelete="CASCADE"),
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, nullable=False
    )

    mitre_tactic_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), nullable=True
    )
    mitre_technique_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), nullable=True
    )

    event = relationship("Event", back_populates="targets", lazy="joined")
    anchors = relationship("Anchor", back_populates="target", lazy="selectin")


class Anchor(Base):
    __tablename__ = "anchors"
    __table_args__ = {"schema": "forgerange"}

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )

    target_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("forgerange.targets.id", ondelete="CASCADE"),
        nullable=True,
    )

    name: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    points: Mapped[int] = mapped_column(Integer, default=100, nullable=False)
    cvss_weight: Mapped[Optional[Numeric]] = mapped_column(Numeric, nullable=True)

    mitre_technique_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), nullable=True
    )
    mitre_tactic_id: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, nullable=False
    )

    target = relationship("Target", back_populates="anchors", lazy="joined")


class EventsLog(Base):
    __tablename__ = "events_log"
    __table_args__ = {"schema": "forgerange"}

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )

    user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("forgerange.users.id", ondelete="SET NULL"),
        nullable=True,
    )
    team_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("forgerange.teams.id", ondelete="SET NULL"),
        nullable=True,
    )
    event_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("forgerange.events.id", ondelete="CASCADE"),
        nullable=True,
    )
    anchor_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("forgerange.anchors.id"),
        nullable=True,
    )

    action: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    score_delta: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    evidence: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    timestamp: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, nullable=False
    )

    # To keep things simple and avoid circular relationship hell,
    # we are NOT wiring back_populates here yet.
    # When you want analytics / drill-downs, we can add:
    # user = relationship("User", lazy="joined")
    # team = relationship("Team", lazy="joined")
    # event = relationship("Event", lazy="joined")
    # anchor = relationship("Anchor", lazy="joined")


# ============================================================
# LEGACY / AUXILIARY TABLES (public schema)
# We map them minimally, without relationships to core models.
# ============================================================


class Capture(Base):
    __tablename__ = "captures"
    __table_args__ = {"schema": "public"}

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    anchor_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    team_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    captured_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    score: Mapped[float] = mapped_column(Numeric, nullable=False)
    time_spent_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    posted_to_lrs: Mapped[bool] = mapped_column(Boolean, nullable=False)


class TeamMember(Base):
    __tablename__ = "team_members"
    __table_args__ = {"schema": "public"}

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    team_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    role_in_team: Mapped[str] = mapped_column(Text, nullable=False)
    joined_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)


class LrsConnection(Base):
    __tablename__ = "lrs_connections"
    __table_args__ = {"schema": "public"}

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    world_key: Mapped[str] = mapped_column(Text, nullable=False)
    base_url: Mapped[str] = mapped_column(Text, nullable=False)
    auth_type: Mapped[str] = mapped_column(Text, nullable=False)
    client_id: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    client_secret: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, nullable=False
    )


class XapiProfile(Base):
    __tablename__ = "xapi_profile"
    __table_args__ = {"schema": "public"}

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    name: Mapped[str] = mapped_column(Text, nullable=False)
    version: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[Optional[str]] = mapped_column(Text, default="active", nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, nullable=False
    )

    activities = relationship("XapiActivity", back_populates="profile", lazy="selectin")
    extensions = relationship("XapiExtension", back_populates="profile", lazy="selectin")
    verbs = relationship("XapiVerb", back_populates="profile", lazy="selectin")


class XapiActivity(Base):
    __tablename__ = "xapi_activities"
    __table_args__ = {"schema": "public"}

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    profile_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("public.xapi_profile.id", ondelete="CASCADE"),
        nullable=False,
    )
    iri: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    type: Mapped[str] = mapped_column(Text, nullable=False)
    canonical_name: Mapped[str] = mapped_column(Text, nullable=False)

    profile = relationship("XapiProfile", back_populates="activities", lazy="joined")


class XapiExtension(Base):
    __tablename__ = "xapi_extensions"
    __table_args__ = {"schema": "public"}

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    profile_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("public.xapi_profile.id", ondelete="CASCADE"),
        nullable=False,
    )
    iri: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    key: Mapped[str] = mapped_column(Text, nullable=False)
    value_type: Mapped[str] = mapped_column(Text, nullable=False)

    profile = relationship("XapiProfile", back_populates="extensions", lazy="joined")


class XapiVerb(Base):
    __tablename__ = "xapi_verbs"
    __table_args__ = {"schema": "public"}

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    profile_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("public.xapi_profile.id", ondelete="CASCADE"),
        nullable=False,
    )
    iri: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    canonical_name: Mapped[str] = mapped_column(Text, nullable=False)

    profile = relationship("XapiProfile", back_populates="verbs", lazy="joined")

