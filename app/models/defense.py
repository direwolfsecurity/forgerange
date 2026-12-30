# app/models/defense.py
#
# Defense events (migration 034): the scored side of a CCDC-style event.
# The service checker runs the rounds; ForgeRange keeps each scored round's
# results for the whole event, plus the white cell's adjustments.

from datetime import datetime
from decimal import Decimal
from typing import Optional
import uuid

from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, Integer, Numeric, Text, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class EventDefense(Base):
    """One defense event's settings and where it stands (setup, running, paused, ended)."""

    __tablename__ = "event_defense"
    __table_args__ = {"schema": "forgerange"}

    event_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("forgerange.events.id", ondelete="CASCADE"), primary_key=True
    )
    path_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("forgerange.content_paths.id", ondelete="SET NULL")
    )
    round_minutes: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("15"))
    weights: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    board_visible: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    public_key: Mapped[Optional[str]] = mapped_column(Text, unique=True)
    state: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'setup'"))
    first_round: Mapped[Optional[int]] = mapped_column(Integer)
    last_round: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("now()"))
    # Red scoring numbers (migration 036), tunable before start.
    beacon_root_points: Mapped[Decimal] = mapped_column(Numeric(8, 2), nullable=False, server_default=text("15"))
    beacon_user_points: Mapped[Decimal] = mapped_column(Numeric(8, 2), nullable=False, server_default=text("10"))
    winback_percent: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, server_default=text("50"))
    # Migration 035
    grey_snapshot: Mapped[Optional[str]] = mapped_column(Text)
    start_report: Mapped[list] = mapped_column(JSONB, nullable=False, server_default=text("'[]'::jsonb"))
    score_by_name: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    team_domains: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    # Freeze at End (migration 037): when the final copy was made.
    frozen_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    hostnames: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    red_points: Mapped[Decimal] = mapped_column(Numeric(8, 2), nullable=False, server_default=text("25"))
    ir_points: Mapped[Decimal] = mapped_column(Numeric(8, 2), nullable=False, server_default=text("50"))
    # Objectives (migration 040): how captures score, and the limits that protect blue.
    tier_percents: Mapped[list] = mapped_column(
        JSONB, nullable=False, server_default=text("'[100, 75, 50]'::jsonb"))
    tier_after_percent: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, server_default=text("0"))
    capture_by: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'team'"))
    repeat_pays: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    who_submits: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'red'"))
    red_cap_percent: Mapped[Optional[Decimal]] = mapped_column(Numeric(6, 2), server_default=text("50"))
    floor_at_zero: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    paused_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    # The range sensor (migration 041): how far its alerts have been copied
    # (the sensor's clock), when ForgeRange last asked, and the last problem.
    sensor_pulled_until: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    sensor_pulled_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    sensor_error: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))


class EventRoundResult(Base):
    """One scored round x team x service, as the checker found it."""

    __tablename__ = "event_round_results"
    __table_args__ = {"schema": "forgerange"}

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    event_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("forgerange.events.id", ondelete="CASCADE"), nullable=False
    )
    round: Mapped[int] = mapped_column(Integer, nullable=False)
    round_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    team_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("forgerange.teams.id", ondelete="SET NULL")
    )
    team_name: Mapped[str] = mapped_column(Text, nullable=False)
    service: Mapped[str] = mapped_column(Text, nullable=False)
    check_name: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    level: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    max_level: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    weight: Mapped[Decimal] = mapped_column(Numeric(8, 2), nullable=False, server_default=text("0"))
    points: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, server_default=text("0"))
    problem: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))


class EventAdjustment(Base):
    """Points the white cell adds or takes away, always with a reason."""

    __tablename__ = "event_adjustments"
    __table_args__ = {"schema": "forgerange"}

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    event_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("forgerange.events.id", ondelete="CASCADE"), nullable=False
    )
    team_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("forgerange.teams.id", ondelete="CASCADE"), nullable=False
    )
    kind: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'white'"))
    points: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("forgerange.users.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("now()"))


class EventRedFinding(Base):
    """Something red did to a team: from the Caldera red ledger or typed in by the white cell."""

    __tablename__ = "event_red_findings"
    __table_args__ = {"schema": "forgerange"}

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    event_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("forgerange.events.id", ondelete="CASCADE"), nullable=False
    )
    team_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("forgerange.teams.id", ondelete="SET NULL")
    )
    team_name: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    happened_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    tactic: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    technique_id: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    technique_name: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    target: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    ability: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    operation: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    source: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'caldera'"))
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'counted'"))
    points: Mapped[Decimal] = mapped_column(Numeric(8, 2), nullable=False, server_default=text("0"))
    note: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    key: Mapped[str] = mapped_column(Text, nullable=False)
    # Who earns the points (blue still loses them), and the scoring round a
    # beacon finding belongs to (null for Caldera, white and claim findings).
    red_team_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("forgerange.teams.id", ondelete="SET NULL")
    )
    red_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("forgerange.users.id", ondelete="SET NULL")
    )
    round: Mapped[Optional[int]] = mapped_column(Integer)
    # A capture (migration 040): its objective, and what blue loses for it
    # (null = the same as red earned).
    objective_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("forgerange.event_objectives.id", ondelete="SET NULL")
    )
    blue_points: Mapped[Optional[Decimal]] = mapped_column(Numeric(8, 2))
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("now()"))


class EventRedAgent(Base):
    """A red player's beacon identity for one event. The token goes in dw-beacon
    on a box the player has taken, and is their king-of-the-hill handle too."""

    __tablename__ = "event_red_agents"
    __table_args__ = {"schema": "forgerange"}

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    event_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("forgerange.events.id", ondelete="CASCADE"), nullable=False
    )
    red_team_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("forgerange.teams.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("forgerange.users.id", ondelete="SET NULL")
    )
    handle: Mapped[str] = mapped_column(Text, nullable=False)
    token: Mapped[str] = mapped_column(Text, nullable=False)
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("now()"))


class EventBeaconPing(Base):
    """One box a red agent has called home from, newest call kept. first_seen to
    last_seen is how long red has owned the box without blue noticing."""

    __tablename__ = "event_beacon_pings"
    __table_args__ = {"schema": "forgerange"}

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    event_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("forgerange.events.id", ondelete="CASCADE"), nullable=False
    )
    agent_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("forgerange.event_red_agents.id", ondelete="CASCADE"), nullable=False
    )
    blue_team_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("forgerange.teams.id", ondelete="SET NULL")
    )
    box_host: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    box_address: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    privilege: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'user'"))
    first_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("now()"))
    last_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("now()"))
    pings: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("1"))


class EventInject(Base):
    """A business task the white cell gives every team (released_at NULL = not out yet)."""

    __tablename__ = "event_injects"
    __table_args__ = {"schema": "forgerange"}

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    event_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("forgerange.events.id", ondelete="CASCADE"), nullable=False
    )
    title: Mapped[str] = mapped_column(Text, nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    points: Mapped[Decimal] = mapped_column(Numeric(8, 2), nullable=False, server_default=text("25"))
    due_minutes: Mapped[Optional[int]] = mapped_column(Integer)
    released_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    due_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("now()"))


class EventInjectAnswer(Base):
    """One team's answer to one inject, and the white cell's score for it."""

    __tablename__ = "event_inject_answers"
    __table_args__ = {"schema": "forgerange"}

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    inject_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("forgerange.event_injects.id", ondelete="CASCADE"), nullable=False
    )
    team_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("forgerange.teams.id", ondelete="CASCADE"), nullable=False
    )
    answer: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    submitted_by: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True))
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("now()"))
    score: Mapped[Optional[Decimal]] = mapped_column(Numeric(8, 2))
    feedback: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    scored_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))


class EventIncidentReport(Base):
    """A team's report of an attack it found, scored by the white cell."""

    __tablename__ = "event_incident_reports"
    __table_args__ = {"schema": "forgerange"}

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    event_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("forgerange.events.id", ondelete="CASCADE"), nullable=False
    )
    team_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("forgerange.teams.id", ondelete="CASCADE"), nullable=False
    )
    title: Mapped[str] = mapped_column(Text, nullable=False)
    detected_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    target: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    technique_id: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    summary: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    actions: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    submitted_by: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True))
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("now()"))
    score: Mapped[Optional[Decimal]] = mapped_column(Numeric(8, 2))
    feedback: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    finding_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("forgerange.event_red_findings.id", ondelete="SET NULL")
    )
    # The range sensor alert the white cell matched the report to (migration 041).
    alert_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("forgerange.event_sensor_alerts.id", ondelete="SET NULL")
    )
    scored_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))


class EventSensorAlert(Base):
    """One range sensor IDS alert to or from a team's seat network during an event
    (migration 041). Shown on the timeline; never gives or takes points."""

    __tablename__ = "event_sensor_alerts"
    __table_args__ = {"schema": "forgerange"}

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    event_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("forgerange.events.id", ondelete="CASCADE"), nullable=False
    )
    team_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("forgerange.teams.id", ondelete="SET NULL")
    )
    team_name: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    sid: Mapped[int] = mapped_column(BigInteger, nullable=False, server_default=text("0"))
    signature: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    category: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    severity: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("3"))
    src: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    sport: Mapped[Optional[int]] = mapped_column(Integer)
    dst: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    dport: Mapped[Optional[int]] = mapped_column(Integer)
    proto: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    key: Mapped[str] = mapped_column(Text, nullable=False)


class EventFinalTeam(Base):
    """A team's final result in an ended event (migration 037). Copied at End:
    later team, roster or setting changes never rewrite it."""

    __tablename__ = "event_final_teams"
    __table_args__ = {"schema": "forgerange"}

    event_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("forgerange.events.id", ondelete="CASCADE"), primary_key=True
    )
    team_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    team_name: Mapped[str] = mapped_column(Text, nullable=False)
    side: Mapped[str] = mapped_column(Text, nullable=False)
    rank: Mapped[int] = mapped_column(Integer, nullable=False)
    teams_in_event: Mapped[int] = mapped_column(Integer, nullable=False)
    total: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    service_points: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    possible: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    injects: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    incidents: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    red: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    red_earned: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    adjustments: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    # Migration 047: what a blue team earned with questions about its own network.
    questions: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, server_default=text("0"))
    rounds: Mapped[int] = mapped_column(Integer, nullable=False)
    frozen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("now()"))


class EventFinalMember(Base):
    """Who was on a team when the event ended (migration 037)."""

    __tablename__ = "event_final_members"
    __table_args__ = {"schema": "forgerange"}

    event_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("forgerange.events.id", ondelete="CASCADE"), primary_key=True
    )
    team_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    username: Mapped[str] = mapped_column(Text, nullable=False)
