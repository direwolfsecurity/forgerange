from datetime import datetime
from sqlalchemy import (
    Column, String, Integer, DateTime, Boolean, ForeignKey,
    Text, Float, JSON, Enum, UniqueConstraint
)
from sqlalchemy.dialects.postgresql import UUID, INET
from sqlalchemy.orm import relationship, Mapped, mapped_column, declarative_base
import uuid
import enum

Base = declarative_base()


# ==============================================================
# ENUM DEFINITIONS
# ==============================================================

class RoleType(enum.Enum):
    player = "player"
    team_leader = "team_leader"
    admin = "admin"


class EventPhase(enum.Enum):
    prereg = "Pre-Reg"
    reg = "Registration"
    prep = "Preparation"
    active = "Active"
    pause = "Paused"
    reporting = "Reporting"
    archive = "Archive"


# ==============================================================
# CORE MODELS
# ==============================================================

class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    handle: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    first_name: Mapped[str] = mapped_column(String(64))
    last_name: Mapped[str] = mapped_column(String(64))
    email: Mapped[str] = mapped_column(String(120), unique=True)
    password_hash: Mapped[str] = mapped_column(String(256))
    role: Mapped[RoleType] = mapped_column(Enum(RoleType), default=RoleType.player)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    teams = relationship("TeamMember", back_populates="user")
    captures = relationship("Capture", back_populates="user")


class Team(Base):
    __tablename__ = "teams"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    invite_code: Mapped[str] = mapped_column(String(32), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    members = relationship("TeamMember", back_populates="team")
    captures = relationship("Capture", back_populates="team")


class TeamMember(Base):
    __tablename__ = "team_members"
    __table_args__ = (UniqueConstraint("team_id", "user_id", name="uq_team_user"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    team_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("teams.id", ondelete="CASCADE"))
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    role_in_team: Mapped[str] = mapped_column(String(64))
    joined_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    team = relationship("Team", back_populates="members")
    user = relationship("User", back_populates="teams")


class Event(Base):
    __tablename__ = "events"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    title: Mapped[str] = mapped_column(String(128), nullable=False)
    description: Mapped[str] = mapped_column(Text)
    organizer: Mapped[str] = mapped_column(String(128))
    theme: Mapped[str] = mapped_column(String(64))
    phase: Mapped[EventPhase] = mapped_column(Enum(EventPhase), default=EventPhase.prereg)
    start_time: Mapped[datetime] = mapped_column(DateTime)
    end_time: Mapped[datetime] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    targets = relationship("Target", back_populates="event")
    anchors = relationship("Anchor", back_populates="event")


class Target(Base):
    __tablename__ = "targets"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    event_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("events.id", ondelete="CASCADE"))
    hostname: Mapped[str] = mapped_column(String(128))
    ip: Mapped[str] = mapped_column(INET)
    os: Mapped[str] = mapped_column(String(64))
    cvss: Mapped[float] = mapped_column(Float)
    cve: Mapped[str] = mapped_column(String(64))
    category: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    event = relationship("Event", back_populates="targets")
    anchors = relationship("Anchor", back_populates="target")


class Anchor(Base):
    __tablename__ = "anchors"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    event_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("events.id", ondelete="CASCADE"))
    target_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("targets.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    description: Mapped[str] = mapped_column(Text)
    cvss: Mapped[float] = mapped_column(Float)
    mitre_stage: Mapped[str] = mapped_column(String(64))
    dreyfus_level: Mapped[str] = mapped_column(String(32))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    event = relationship("Event", back_populates="anchors")
    target = relationship("Target", back_populates="anchors")
    captures = relationship("Capture", back_populates="anchor")


class Capture(Base):
    __tablename__ = "captures"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    anchor_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("anchors.id", ondelete="CASCADE"))
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    team_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("teams.id", ondelete="CASCADE"))
    captured_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    score: Mapped[float] = mapped_column(Float, default=0.0)
    time_spent_ms: Mapped[int] = mapped_column(Integer, default=0)
    posted_to_lrs: Mapped[bool] = mapped_column(Boolean, default=False)

    anchor = relationship("Anchor", back_populates="captures")
    user = relationship("User", back_populates="captures")
    team = relationship("Team", back_populates="captures")

