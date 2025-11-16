from sqlalchemy import Column, String, Integer, Float, Boolean, JSON, DateTime, ForeignKey, Numeric
from sqlalchemy.dialects.postgresql import UUID, INET
from sqlalchemy.ext.declarative import declarative_base
from datetime import datetime
Base = declarative_base()

# ---------------- Core Entities ---------------- #
class Team(Base):
    __tablename__ = "teams"
    __table_args__ = {"schema": "forgerange"}
    id = Column(UUID(as_uuid=True), primary_key=True)
    name = Column(String)
    league_id = Column(UUID)
    total_points = Column(Integer, default=0)
    challenges_solved = Column(Integer, default=0)
    institution = Column(String)
    coach_name = Column(String)
    coach_email = Column(String)


class Challenge(Base):
    __tablename__ = "challenges"
    __table_args__ = {"schema": "forgerange"}
    id = Column(UUID(as_uuid=True), primary_key=True)
    name = Column(String)
    description = Column(String)
    category = Column(String)
    difficulty = Column(String)
    points = Column(Integer)
    dollar_value = Column(Float)
    flag = Column(String)
    hints = Column(JSON)
    solves = Column(Integer)
    is_active = Column(Boolean, default=True)


class Submission(Base):
    __tablename__ = "submissions"
    __table_args__ = {"schema": "forgerange"}
    id = Column(UUID(as_uuid=True), primary_key=True)
    team_id = Column(UUID, ForeignKey("forgerange.teams.id"))
    challenge_id = Column(UUID, ForeignKey("forgerange.challenges.id"))
    submitted_flag = Column(String)
    is_correct = Column(Boolean)
    points_earned = Column(Integer)


class Event(Base):
    __tablename__ = "events"
    __table_args__ = {"schema": "forgerange"}
    id = Column(UUID(as_uuid=True), primary_key=True)
    name = Column(String)
    description = Column(String)
    season_id = Column(UUID)
    start_date = Column(DateTime)
    end_date = Column(DateTime)
    location_type = Column(String)
    location_address = Column(String)
    competition_type = Column(String)
    max_team_size = Column(Integer)
    registration_open = Column(Boolean)
    is_active = Column(Boolean)


class Target(Base):
    __tablename__ = "targets"
    __table_args__ = {"schema": "forgerange"}
    id = Column(UUID(as_uuid=True), primary_key=True)
    name = Column(String)
    description = Column(String)
    proxmox_server_id = Column(UUID)
    vm_id = Column(String)
    ip_address = Column(INET)
    latitude = Column(Float)
    longitude = Column(Float)
    os_type = Column(String)
    os_version = Column(String)
    critical_infrastructure_sector = Column(String)
    status = Column(String)
    notes = Column(String)


# ---------------- Extension / cws_ext ---------------- #
class Router(Base):
    __tablename__ = "routers"
    __table_args__ = {"schema": "cws_ext"}
    id = Column(UUID(as_uuid=True), primary_key=True)
    name = Column(String)
    description = Column(String)
    ip_address = Column(INET)
    latitude = Column(Float)
    longitude = Column(Float)
    model = Column(String)
    vendor = Column(String)
    status = Column(String)
    snmp_enabled = Column(Boolean)
    snmp_version = Column(String)
    snmp_community_string = Column(String)
    snmp_v3_username = Column(String)
    snmp_v3_auth_protocol = Column(String)
    snmp_v3_auth_password = Column(String)
    snmp_v3_priv_protocol = Column(String)
    snmp_v3_priv_password = Column(String)
    snmp_port = Column(Integer)
    last_health_check = Column(DateTime)
    notes = Column(String)


class ResourceType(Base):
    __tablename__ = "resource_types"
    __table_args__ = {"schema": "cws_ext"}
    id = Column(UUID(as_uuid=True), primary_key=True)
    name = Column(String, unique=True)
    unit = Column(String)
    category = Column(String)
    icon = Column(String)
    base_value = Column(Float)
    is_tradeable = Column(Boolean)
    decay_rate = Column(Float)
    storage_capacity_default = Column(Float)
    critical_infrastructure_sectors = Column(JSON)


class ResourceGenerator(Base):
    __tablename__ = "resource_generators"
    __table_args__ = {"schema": "cws_ext"}
    id = Column(UUID(as_uuid=True), primary_key=True)
    target_id = Column(UUID, ForeignKey("forgerange.targets.id"))
    resource_type_id = Column(UUID, ForeignKey("cws_ext.resource_types.id"))
    generation_rate = Column(Float)
    current_rate = Column(Float)
    requires_services = Column(JSON)
    efficiency_multiplier = Column(Float, default=1.0)
    controlled_by_team_id = Column(UUID, ForeignKey("forgerange.teams.id"))
    control_mechanism = Column(String)
    last_control_change = Column(DateTime)
    total_generated = Column(Float, default=0)
    is_active = Column(Boolean, default=True)
class BankAccount(Base):
    __tablename__ = "bank_accounts"
    __table_args__ = {"schema": "cws_ext"}
    id = Column(UUID(as_uuid=True), primary_key=True)
    team_id = Column(UUID, ForeignKey("forgerange.teams.id"))
    balance = Column(Numeric(12, 2), default=0)
    starting_balance = Column(Numeric(12, 2), default=0)
    total_earned = Column(Numeric(12, 2), default=0)
    total_spent = Column(Numeric(12, 2), default=0)
    total_received = Column(Numeric(12, 2), default=0)
    is_frozen = Column(Boolean, default=False)
    frozen_reason = Column(String)

class Transaction(Base):
    __tablename__ = "transactions"
    __table_args__ = {"schema": "cws_ext"}
    id = Column(UUID(as_uuid=True), primary_key=True)
    from_team_id = Column(UUID, ForeignKey("forgerange.teams.id"))
    to_team_id = Column(UUID, ForeignKey("forgerange.teams.id"))
    amount = Column(Numeric(12, 2))
    transaction_type = Column(String)
    reference_id = Column(UUID)
    description = Column(String)
    status = Column(String)
    meta = Column(JSON)

class TeamResourceInventory(Base):
    __tablename__ = "team_resource_inventory"
    __table_args__ = {"schema": "cws_ext"}
    id = Column(UUID(as_uuid=True), primary_key=True)
    team_id = Column(UUID, ForeignKey("forgerange.teams.id"))
    resource_type_id = Column(UUID, ForeignKey("cws_ext.resource_types.id"))
    current_amount = Column(Float, default=0)
    storage_capacity = Column(Float, default=0)
    total_generated = Column(Float, default=0)
    total_consumed = Column(Float, default=0)
    total_traded_away = Column(Float, default=0)
    total_traded_received = Column(Float, default=0)
    generation_rate_per_hour = Column(Float, default=0)
    consumption_rate_per_hour = Column(Float, default=0)
    last_updated = Column(DateTime)

class ResourceTransaction(Base):
    __tablename__ = "resource_transactions"
    __table_args__ = {"schema": "cws_ext"}
    id = Column(UUID(as_uuid=True), primary_key=True)
    from_team_id = Column(UUID, ForeignKey("forgerange.teams.id"))
    to_team_id = Column(UUID, ForeignKey("forgerange.teams.id"))
    resource_type_id = Column(UUID, ForeignKey("cws_ext.resource_types.id"))
    amount = Column(Float, default=0)
    transaction_type = Column(String)
    generator_id = Column(UUID)
    target_id = Column(UUID)
    dollar_value = Column(Numeric(12, 2))
    meta = Column(JSON)
class ServiceCheckLog(Base):
    __tablename__ = "service_check_log"
    __table_args__ = {"schema": "cws_ext"}
    id = Column(UUID(as_uuid=True), primary_key=True)
    target_id = Column(UUID, ForeignKey("forgerange.targets.id"))
    service_name = Column(String)
    check_type = Column(String)
    status = Column(String)
    response_time_ms = Column(Float)
    details = Column(JSON)
    controlled_by_team_id = Column(UUID, ForeignKey("forgerange.teams.id"))
    points_awarded = Column(Integer, default=0)
    resources_generated = Column(Float, default=0)
    created_at = Column(DateTime, default=datetime.utcnow)

class ChatMessage(Base):
    __tablename__ = "chat_messages"
    __table_args__ = {"schema": "cws_ext"}
    id = Column(UUID(as_uuid=True), primary_key=True)
    from_team_id = Column(UUID, ForeignKey("forgerange.teams.id"))
    to_team_id = Column(UUID, ForeignKey("forgerange.teams.id"))
    message = Column(String)
    message_type = Column(String, default="text")
    is_read = Column(Boolean, default=False)
    transaction_id = Column(UUID)
    meta = Column(JSON)
    is_flagged = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)

