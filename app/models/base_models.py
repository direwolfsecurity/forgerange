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
from sqlalchemy.orm import (
    relationship,
    Mapped,
    mapped_column,
    declarative_base,
)

Base = declarative_base()

# ============================================================
# ENUMS
# ============================================================

class RoleType(str, enum.Enum):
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
# NEW: ORGANIZATION MODEL
# ============================================================

class Organization(Base):
    __tablename__ = "organizations"
    __table_args__ = {"schema": "forgerange"}

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )

    name: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, nullable=False
    )

    # Relationships
    teams: Mapped[List["Team"]] = relationship(
        "Team", back_populates="organization", lazy="selectin"
    )
    users: Mapped[List["User"]] = relationship(
        "User", back_populates="organization", lazy="selectin"
    )


# ============================================================
# TEAM MODEL (UPDATED WITH LOGO UPLOAD)
# ============================================================

class Team(Base):
    __tablename__ = "teams"
    __table_args__ = {"schema": "forgerange"}

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )

    name: Mapped[str] = mapped_column(Text, nullable=False)
    logo_url: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    color: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    org_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("forgerange.organizations.id", ondelete="SET NULL"),
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, nullable=False
    )

    organization: Mapped[Optional["Organization"]] = relationship(
        "Organization", back_populates="teams", lazy="joined"
    )

    # NEW — team memberships (replaces team.users relationship)
    members: Mapped[List["TeamMember"]] = relationship(
        "TeamMember",
        back_populates="team",
        lazy="selectin",
        cascade="all, delete-orphan",
    )
# ============================================================
# USER MODEL (UPDATED WITH ORG FK AND MULTI-ROLE SUPPORT)
# ============================================================



class User(Base):
    __tablename__ = "users"
    __table_args__ = {"schema": "forgerange"}

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )

    username: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    email: Mapped[Optional[str]] = mapped_column(Text, nullable=True, unique=True)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)

    # Legacy single-role (kept for backward compatibility)
    role: Mapped[RoleType] = mapped_column(
        SQLEnum(RoleType, name="role_type", native_enum=False),
        nullable=False,
        default=RoleType.player,
    )

    # NEW — multiple platform-level roles
    platform_roles: Mapped[List[str]] = mapped_column(
        ARRAY(Text),
        nullable=False,
        default=list,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, nullable=False
    )

    # FK to Organization
    org_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("forgerange.organizations.id", ondelete="SET NULL"),
        nullable=True,
    )

    # Avatar settings
    avatar_variant: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    avatar_color: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Relationships
    organization: Mapped[Optional["Organization"]] = relationship(
        "Organization", back_populates="users", lazy="joined"
    )

    # NEW — relationship to team memberships
    team_memberships: Mapped[List["TeamMember"]] = relationship(
        "TeamMember",
        back_populates="user",
        lazy="selectin",
        cascade="all, delete-orphan",
    )
# ============================================================
# TEAM ROLE MODEL  (INT-BASED — BEST PRACTICE)
# ============================================================
class TeamRole(Base):
    __tablename__ = "team_roles"
    __table_args__ = {"schema": "forgerange"}

    id: Mapped[int] = mapped_column(
        Integer, primary_key=True, autoincrement=True
    )

    name: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    members: Mapped[List["TeamMember"]] = relationship(
        "TeamMember",
        back_populates="team_role",
        lazy="selectin",
    )
# ============================================================
# TEAM MEMBER MODEL (FIXED: team_role_id is INT)
# ============================================================
class TeamMember(Base):
    __tablename__ = "team_members"
    __table_args__ = {"schema": "forgerange"}

    # UUID primary key
    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), 
        primary_key=True, 
        default=uuid.uuid4
    )

    # TEAM (UUID FK)
    team_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("forgerange.teams.id", ondelete="CASCADE"),
        nullable=False,
    )

    # USER (UUID FK)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("forgerange.users.id", ondelete="CASCADE"),
        nullable=False,
    )

    # TEAM ROLE (INT FK — FIXED!)
    team_role_id: Mapped[Optional[int]] = mapped_column(
        Integer,
        ForeignKey("forgerange.team_roles.id", ondelete="SET NULL"),
        nullable=True,
    )

    # When user joined team
    joined_at: Mapped[datetime] = mapped_column(
        DateTime, 
        default=datetime.utcnow, 
        nullable=False
    )

    # -----------------------------------------------------------
    # RELATIONSHIPS
    # -----------------------------------------------------------

    # Parent team
    team: Mapped["Team"] = relationship(
        "Team",
        back_populates="members",
        lazy="joined",
    )

    # User on team
    user: Mapped["User"] = relationship(
        "User",
        back_populates="team_memberships",
        lazy="joined",
    )

    # Role (optional)
    team_role: Mapped[Optional["TeamRole"]] = relationship(
        "TeamRole",
        back_populates="members",
        lazy="selectin",
    )




# ============================================================
# EVENT, TARGET, ANCHOR, LOG, AND ALL OTHER MODELS
# (UNCHANGED)
# ============================================================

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

    phase: Mapped[Optional[EventPhase]] = mapped_column(
        SQLEnum(EventPhase, name="event_phase", native_enum=False),
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, nullable=False
    )

    mitre_technique_id: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True))
    mitre_tactic_id: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True))

    is_active: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    targets = relationship("Target", back_populates="event", lazy="selectin")


class Target(Base):
    __tablename__ = "targets"
    __table_args__ = {"schema": "forgerange"}

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )

    hostname: Mapped[Optional[str]] = mapped_column(Text)
    ip_address: Mapped[Optional[str]] = mapped_column(INET)
    os: Mapped[Optional[str]] = mapped_column(Text)
    cvss: Mapped[Optional[Numeric]] = mapped_column(Numeric)
    cve: Mapped[Optional[str]] = mapped_column(Text)

    services: Mapped[Optional[List[str]]] = mapped_column(ARRAY(Text))
    difficulty_level: Mapped[int] = mapped_column(Integer, default=1, nullable=False)

    event_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("forgerange.events.id", ondelete="CASCADE"),
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, nullable=False
    )

    mitre_tactic_id: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True))
    mitre_technique_id: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True))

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
    )

    name: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text)
    points: Mapped[int] = mapped_column(Integer, default=100, nullable=False)

    cvss_weight: Mapped[Optional[Numeric]] = mapped_column(Numeric)

    mitre_technique_id: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True))
    mitre_tactic_id: Mapped[Optional[str]] = mapped_column(Text)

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
    )
    team_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("forgerange.teams.id", ondelete="SET NULL"),
    )
    event_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("forgerange.events.id", ondelete="CASCADE"),
    )
    anchor_id: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True))

    action: Mapped[Optional[str]] = mapped_column(Text)
    score_delta: Mapped[int] = mapped_column(Integer, default=0)
    evidence: Mapped[Optional[str]] = mapped_column(Text)

    timestamp: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, nullable=False
    )


# ALL PUBLIC-SCHEMA MODELS (UNCHANGED)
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



class LrsConnection(Base):
    __tablename__ = "lrs_connections"
    __table_args__ = {"schema": "public"}

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    world_key: Mapped[str] = mapped_column(Text, nullable=False)
    base_url: Mapped[str] = mapped_column(Text, nullable=False)
    auth_type: Mapped[str] = mapped_column(Text, nullable=False)
    client_id: Mapped[Optional[str]] = mapped_column(Text)
    client_secret: Mapped[Optional[str]] = mapped_column(Text)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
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
    status: Mapped[Optional[str]] = mapped_column(Text, default="active")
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
    )
    iri: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    canonical_name: Mapped[str] = mapped_column(Text, nullable=False)

    profile = relationship("XapiProfile", back_populates="verbs", lazy="joined")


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
    status: Mapped[Optional[str]] = mapped_column(Text, default="unknown")
    last_checked: Mapped[Optional[datetime]] = mapped_column(DateTime)

    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, nullable=False
    )
