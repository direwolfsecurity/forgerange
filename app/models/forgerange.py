from typing import Any, Optional
import datetime
import decimal
import enum
import uuid

from sqlalchemy import BigInteger, Boolean, CheckConstraint, Column, DateTime, Double, Enum, ForeignKeyConstraint, Index, Integer, JSON, Numeric, PrimaryKeyConstraint, String, Table, Text, UniqueConstraint, Uuid, text
from sqlalchemy.dialects.postgresql import ARRAY, INET, JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

class Base(DeclarativeBase):
    pass


class DreyfusLevel(str, enum.Enum):
    NOVICE = 'novice'
    ADVANCED_BEGINNER = 'advanced_beginner'
    COMPETENT = 'competent'
    PROFICIENT = 'proficient'
    EXPERT = 'expert'


class EvidenceActorType(str, enum.Enum):
    USER = 'user'
    TEAM = 'team'
    SYSTEM = 'system'
    SENSOR = 'sensor'


class SkillEdgeType(str, enum.Enum):
    PREREQUISITE = 'prerequisite'
    RELATED = 'related'
    REINFORCES = 'reinforces'


class SkillNodeKind(str, enum.Enum):
    CAPABILITY = 'capability'
    TACTIC = 'tactic'
    TECHNIQUE = 'technique'
    SUBTECHNIQUE = 'subtechnique'


class Cves(Base):
    __tablename__ = 'cves'
    __table_args__ = (
        PrimaryKeyConstraint('id', name='cves_pkey'),
        UniqueConstraint('cve_id', name='cves_cve_id_key'),
        {'schema': 'forgerange'}
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, server_default=text('gen_random_uuid()'))
    cve_id: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    updated_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    cvss_score: Mapped[Optional[float]] = mapped_column(Double(53))
    cvss_vector: Mapped[Optional[str]] = mapped_column(Text)
    summary: Mapped[Optional[str]] = mapped_column(Text)
    source_json: Mapped[Optional[dict]] = mapped_column(JSONB)
    cvss_v3_1_score: Mapped[Optional[float]] = mapped_column(Double(53))
    cvss_v3_1_vector: Mapped[Optional[str]] = mapped_column(Text)
    cvss_v3_1_severity: Mapped[Optional[str]] = mapped_column(Text)
    cvss_v4_0_score: Mapped[Optional[float]] = mapped_column(Double(53))
    cvss_v4_0_vector: Mapped[Optional[str]] = mapped_column(Text)
    cvss_v4_0_severity: Mapped[Optional[str]] = mapped_column(Text)

    target_cves: Mapped[list['TargetCves']] = relationship('TargetCves', back_populates='cve')


class Dimensions(Base):
    __tablename__ = 'dimensions'
    __table_args__ = (
        PrimaryKeyConstraint('key', name='dimensions_pkey'),
        {'schema': 'forgerange'}
    )

    key: Mapped[str] = mapped_column(Text, primary_key=True)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    metadata_json: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))

    sensor_dimension_support: Mapped[list['SensorDimensionSupport']] = relationship('SensorDimensionSupport', back_populates='dimensions')
    anchors: Mapped[list['Anchors']] = relationship('Anchors', back_populates='dimensions')
    experience_dimensions: Mapped[list['ExperienceDimensions']] = relationship('ExperienceDimensions', back_populates='dimensions')
    experience_required_sensors: Mapped[list['ExperienceRequiredSensors']] = relationship('ExperienceRequiredSensors', back_populates='dimensions')


class Frameworks(Base):
    __tablename__ = 'frameworks'
    __table_args__ = (
        CheckConstraint("type = ANY (ARRAY['mitre'::text, 'pps'::text, 'research'::text, 'fictional'::text, 'custom'::text])", name='frameworks_type_check'),
        PrimaryKeyConstraint('id', name='frameworks_pkey'),
        UniqueConstraint('key', name='frameworks_key_key'),
        {'schema': 'forgerange'}
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, server_default=text('gen_random_uuid()'))
    key: Mapped[str] = mapped_column(Text, nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    type: Mapped[str] = mapped_column(Text, nullable=False)
    metadata_json: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    version: Mapped[Optional[str]] = mapped_column(Text)
    source_uri: Mapped[Optional[str]] = mapped_column(Text)
    description: Mapped[Optional[str]] = mapped_column(Text)

    anchors: Mapped[list['Anchors']] = relationship('Anchors', back_populates='framework')
    experience_frameworks: Mapped[list['ExperienceFrameworks']] = relationship('ExperienceFrameworks', back_populates='framework')


class IcsMetadata(Base):
    __tablename__ = 'ics_metadata'
    __table_args__ = (
        PrimaryKeyConstraint('id', name='ics_metadata_pkey'),
        UniqueConstraint('target_id', name='ics_metadata_target_id_key'),
        Index('idx_ics_metadata_target', 'target_id'),
        Index('idx_ics_metadata_type', 'ics_type'),
        {'schema': 'forgerange'}
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, server_default=text('gen_random_uuid()'))
    target_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    ics_type: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    updated_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    address: Mapped[Optional[str]] = mapped_column(Text)
    unit_id: Mapped[Optional[int]] = mapped_column(Integer)
    register: Mapped[Optional[int]] = mapped_column(Integer)
    data_type: Mapped[Optional[str]] = mapped_column(Text)
    metadata_json: Mapped[Optional[dict]] = mapped_column(JSONB)


class Industries(Base):
    __tablename__ = 'industries'
    __table_args__ = (
        PrimaryKeyConstraint('id', name='industries_pkey'),
        UniqueConstraint('name', name='industries_name_key'),
        {'schema': 'forgerange'}
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, server_default=text('gen_random_uuid()'))
    name: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    updated_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    description: Mapped[Optional[str]] = mapped_column(Text)

    target_industries: Mapped[list['TargetIndustries']] = relationship('TargetIndustries', back_populates='industry')


class ModeOverlays(Base):
    __tablename__ = 'mode_overlays'
    __table_args__ = (
        PrimaryKeyConstraint('id', name='mode_overlays_pkey'),
        UniqueConstraint('dreyfus_level', name='mode_overlays_dreyfus_level_key'),
        {'schema': 'forgerange'}
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, server_default=text('gen_random_uuid()'))
    name: Mapped[str] = mapped_column(Text, nullable=False)
    dreyfus_level: Mapped[DreyfusLevel] = mapped_column(Enum(DreyfusLevel, values_callable=lambda cls: [member.value for member in cls], name='dreyfus_level'), nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    instruction_policy: Mapped[Optional[dict]] = mapped_column(JSONB)
    hint_policy: Mapped[Optional[dict]] = mapped_column(JSONB)
    exposure_policy: Mapped[Optional[dict]] = mapped_column(JSONB)
    telemetry_policy: Mapped[Optional[dict]] = mapped_column(JSONB)
    evaluation_policy: Mapped[Optional[dict]] = mapped_column(JSONB)

    experience_mode_overlays: Mapped[list['ExperienceModeOverlays']] = relationship('ExperienceModeOverlays', back_populates='mode_overlay')


class Objectives(Base):
    __tablename__ = 'objectives'
    __table_args__ = (
        PrimaryKeyConstraint('id', name='objectives_pkey'),
        Index('ix_objectives_default_dreyfus', 'default_dreyfus_level'),
        {'schema': 'forgerange'}
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, server_default=text('gen_random_uuid()'))
    title: Mapped[str] = mapped_column(Text, nullable=False)
    statement: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    default_dreyfus_level: Mapped[Optional[DreyfusLevel]] = mapped_column(Enum(DreyfusLevel, values_callable=lambda cls: [member.value for member in cls], name='dreyfus_level'))
    success_criteria_json: Mapped[Optional[dict]] = mapped_column(JSONB)
    evidence_requirements_json: Mapped[Optional[dict]] = mapped_column(JSONB)

    objective_edges_from_objective: Mapped[list['ObjectiveEdges']] = relationship('ObjectiveEdges', foreign_keys='[ObjectiveEdges.from_objective_id]', back_populates='from_objective')
    objective_edges_to_objective: Mapped[list['ObjectiveEdges']] = relationship('ObjectiveEdges', foreign_keys='[ObjectiveEdges.to_objective_id]', back_populates='to_objective')
    objective_skill_map: Mapped[list['ObjectiveSkillMap']] = relationship('ObjectiveSkillMap', back_populates='objective')
    remediation_rules: Mapped[list['RemediationRules']] = relationship('RemediationRules', back_populates='target_objective')
    experience_objectives: Mapped[list['ExperienceObjectives']] = relationship('ExperienceObjectives', back_populates='objective')
    evidence_events: Mapped[list['EvidenceEvents']] = relationship('EvidenceEvents', back_populates='objective')


class Organizations(Base):
    __tablename__ = 'organizations'
    __table_args__ = (
        PrimaryKeyConstraint('id', name='organizations_pkey'),
        UniqueConstraint('name', name='organizations_name_key'),
        {'schema': 'forgerange'}
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, server_default=text('gen_random_uuid()'))
    name: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text)
    created_at: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime(True), server_default=text('now()'))

    experiences: Mapped[list['Experiences']] = relationship('Experiences', back_populates='org')
    teams: Mapped[list['Teams']] = relationship('Teams', back_populates='org')
    users: Mapped[list['Users']] = relationship('Users', back_populates='org')
    experience_lifecycle_transitions: Mapped[list['ExperienceLifecycleTransitions']] = relationship('ExperienceLifecycleTransitions', back_populates='actor_org')
    participants: Mapped[list['Participants']] = relationship('Participants', back_populates='org')


class ProxmoxNodes(Base):
    __tablename__ = 'proxmox_nodes'
    __table_args__ = (
        PrimaryKeyConstraint('id', name='proxmox_nodes_pkey'),
        {'schema': 'forgerange'}
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, server_default=text('gen_random_uuid()'))
    ip_address: Mapped[Any] = mapped_column(INET, nullable=False)
    api_url: Mapped[str] = mapped_column(Text, nullable=False)
    username: Mapped[str] = mapped_column(Text, nullable=False)
    password_encrypted: Mapped[str] = mapped_column(Text, nullable=False)
    name: Mapped[Optional[str]] = mapped_column(Text)
    status: Mapped[Optional[str]] = mapped_column(Text, server_default=text("'unknown'::text"))
    last_checked: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime(True))
    created_at: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime(True), server_default=text('now()'))

    proxmox_vms: Mapped[list['ProxmoxVms']] = relationship('ProxmoxVms', back_populates='node')
    experience_sessions: Mapped[list['ExperienceSessions']] = relationship('ExperienceSessions', back_populates='proxmox_node')
    network_bridges: Mapped[list['NetworkBridges']] = relationship('NetworkBridges', back_populates='proxmox_node')


class Sensors(Base):
    __tablename__ = 'sensors'
    __table_args__ = (
        CheckConstraint("type = ANY (ARRAY['hypervisor'::text, 'network'::text, 'host'::text, 'ids'::text, 'physical'::text, 'custom'::text])", name='sensors_type_check'),
        PrimaryKeyConstraint('id', name='sensors_pkey'),
        UniqueConstraint('key', name='sensors_key_key'),
        {'schema': 'forgerange'}
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, server_default=text('gen_random_uuid()'))
    key: Mapped[str] = mapped_column(Text, nullable=False)
    type: Mapped[str] = mapped_column(Text, nullable=False)
    display_name: Mapped[str] = mapped_column(Text, nullable=False)
    emits_json: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    limitations_json: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    metadata_json: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    version: Mapped[Optional[str]] = mapped_column(Text)

    sensor_dimension_support: Mapped[list['SensorDimensionSupport']] = relationship('SensorDimensionSupport', back_populates='sensor')
    experience_required_sensors: Mapped[list['ExperienceRequiredSensors']] = relationship('ExperienceRequiredSensors', back_populates='sensor')
    evidence_events: Mapped[list['EvidenceEvents']] = relationship('EvidenceEvents', back_populates='sensor')
    evidence_records: Mapped[list['EvidenceRecords']] = relationship('EvidenceRecords', back_populates='sensor')


class Services(Base):
    __tablename__ = 'services'
    __table_args__ = (
        PrimaryKeyConstraint('id', name='services_pkey'),
        UniqueConstraint('name', name='uq_services_name'),
        {'schema': 'forgerange'}
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, server_default=text('gen_random_uuid()'))
    name: Mapped[str] = mapped_column(Text, nullable=False)
    protocol: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    updated_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    default_port: Mapped[Optional[int]] = mapped_column(Integer)
    description: Mapped[Optional[str]] = mapped_column(Text)

    target_services: Mapped[list['TargetServices']] = relationship('TargetServices', back_populates='service')


t_skill_assessment_view = Table(
    'skill_assessment_view', Base.metadata,
    Column('user_id', Uuid),
    Column('skill_id', Uuid),
    Column('proficiency', Numeric),
    Column('confidence', Numeric),
    Column('stability', Numeric),
    Column('evidence_count', BigInteger),
    Column('last_evidence_at', DateTime(True)),
    Column('dreyfus_level', Text),
    schema='forgerange'
)


class SkillNodes(Base):
    __tablename__ = 'skill_nodes'
    __table_args__ = (
        ForeignKeyConstraint(['parent_id'], ['forgerange.skill_nodes.id'], ondelete='SET NULL', name='skill_nodes_parent_id_fkey'),
        PrimaryKeyConstraint('id', name='skill_nodes_pkey'),
        Index('ix_skill_nodes_kind', 'kind'),
        Index('ix_skill_nodes_parent_id', 'parent_id'),
        Index('ux_skill_nodes_code', 'code', postgresql_where='(code IS NOT NULL)', unique=True),
        {'schema': 'forgerange'}
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, server_default=text('gen_random_uuid()'))
    kind: Mapped[SkillNodeKind] = mapped_column(Enum(SkillNodeKind, values_callable=lambda cls: [member.value for member in cls], name='skill_node_kind'), nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    code: Mapped[Optional[str]] = mapped_column(Text)
    description: Mapped[Optional[str]] = mapped_column(Text)
    parent_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)

    parent: Mapped[Optional['SkillNodes']] = relationship('SkillNodes', remote_side=[id], back_populates='parent_reverse')
    parent_reverse: Mapped[list['SkillNodes']] = relationship('SkillNodes', remote_side=[parent_id], back_populates='parent')
    objective_skill_map: Mapped[list['ObjectiveSkillMap']] = relationship('ObjectiveSkillMap', back_populates='skill')
    remediation_rules: Mapped[list['RemediationRules']] = relationship('RemediationRules', back_populates='skill')
    skill_edges_from_skill: Mapped[list['SkillEdges']] = relationship('SkillEdges', foreign_keys='[SkillEdges.from_skill_id]', back_populates='from_skill')
    skill_edges_to_skill: Mapped[list['SkillEdges']] = relationship('SkillEdges', foreign_keys='[SkillEdges.to_skill_id]', back_populates='to_skill')
    evidence_events: Mapped[list['EvidenceEvents']] = relationship('EvidenceEvents', back_populates='skill')


class Skills(Base):
    __tablename__ = 'skills'
    __table_args__ = (
        PrimaryKeyConstraint('id', name='skills_pkey'),
        UniqueConstraint('key', name='skills_key_key'),
        {'schema': 'forgerange'}
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, server_default=text('gen_random_uuid()'))
    key: Mapped[str] = mapped_column(Text, nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    framework: Mapped[str] = mapped_column(Text, nullable=False)
    domain: Mapped[str] = mapped_column(Text, nullable=False)
    technique_id: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    description: Mapped[Optional[str]] = mapped_column(Text)

    skill_rules: Mapped[list['SkillRules']] = relationship('SkillRules', back_populates='skill')
    anchor_context_requirements: Mapped[list['AnchorContextRequirements']] = relationship('AnchorContextRequirements', back_populates='skill')
    skill_assertions: Mapped[list['SkillAssertions']] = relationship('SkillAssertions', back_populates='skill')
    skill_progress_state: Mapped[list['SkillProgressState']] = relationship('SkillProgressState', back_populates='skill')


class TargetMitre(Base):
    __tablename__ = 'target_mitre'
    __table_args__ = (
        PrimaryKeyConstraint('id', name='target_mitre_pkey'),
        Index('idx_target_mitre_target', 'target_id'),
        Index('idx_target_mitre_technique', 'technique_id'),
        {'schema': 'forgerange'}
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, server_default=text('gen_random_uuid()'))
    target_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    tactic_id: Mapped[str] = mapped_column(Text, nullable=False)
    technique_id: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    subtechnique_id: Mapped[Optional[str]] = mapped_column(Text)
    notes: Mapped[Optional[str]] = mapped_column(Text)


class TargetScoring(Base):
    __tablename__ = 'target_scoring'
    __table_args__ = (
        PrimaryKeyConstraint('id', name='target_scoring_pkey'),
        UniqueConstraint('target_id', name='target_scoring_target_id_key'),
        {'schema': 'forgerange'}
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, server_default=text('gen_random_uuid()'))
    target_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text('true'))
    base_points: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text('100'))
    first_blood_bonus: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text('50'))
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    updated_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    flag_regex: Mapped[Optional[str]] = mapped_column(Text)
    dynamic_flag_url: Mapped[Optional[str]] = mapped_column(Text)
    metadata_json: Mapped[Optional[dict]] = mapped_column(JSONB)


class TargetTemplates(Base):
    __tablename__ = 'target_templates'
    __table_args__ = (
        PrimaryKeyConstraint('id', name='target_templates_pkey'),
        {'schema': 'forgerange'}
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(String, nullable=False)
    default_settings: Mapped[dict] = mapped_column(JSON, nullable=False)
    industry_ids: Mapped[dict] = mapped_column(JSON, nullable=False)
    service_ids: Mapped[dict] = mapped_column(JSON, nullable=False)
    mitre_technique_ids: Mapped[dict] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime, nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text)
    base_image_ref: Mapped[Optional[str]] = mapped_column(Text)


class Targets(Base):
    __tablename__ = 'targets'
    __table_args__ = (
        PrimaryKeyConstraint('id', name='targets_pkey'),
        Index('idx_targets_active', 'is_active'),
        Index('idx_targets_type', 'target_type'),
        {'schema': 'forgerange'}
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, server_default=text('gen_random_uuid()'))
    name: Mapped[str] = mapped_column(Text, nullable=False)
    target_type: Mapped[str] = mapped_column(Text, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text('true'))
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    updated_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    description: Mapped[Optional[str]] = mapped_column(Text)
    latitude: Mapped[Optional[float]] = mapped_column(Double(53))
    longitude: Mapped[Optional[float]] = mapped_column(Double(53))
    org_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)

    target_instances: Mapped[list['TargetInstances']] = relationship('TargetInstances', back_populates='target')


class TeamRoles(Base):
    __tablename__ = 'team_roles'
    __table_args__ = (
        PrimaryKeyConstraint('id', name='team_roles_pkey'),
        UniqueConstraint('name', name='team_roles_name_key'),
        {'schema': 'forgerange'}
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text)

    team_members: Mapped[list['TeamMembers']] = relationship('TeamMembers', back_populates='team_role')


class AttackTactics(Base):
    __tablename__ = 'attack_tactics'
    __table_args__ = (
        PrimaryKeyConstraint('id', name='attack_tactics_pkey'),
        UniqueConstraint('domain', 'external_id', name='attack_tactics_domain_external_id_key'),
        Index('idx_mitre_attack_tactics_domain', 'domain'),
        {'schema': 'mitre'}
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, server_default=text('gen_random_uuid()'))
    external_id: Mapped[Optional[str]] = mapped_column(Text)
    name: Mapped[Optional[str]] = mapped_column(Text)
    description: Mapped[Optional[str]] = mapped_column(Text)
    shortname: Mapped[Optional[str]] = mapped_column(Text)
    created_at: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime(True), server_default=text('now()'))
    domain: Mapped[Optional[str]] = mapped_column(Text, comment='Domain label for tactic (enterprise|ics|mobile)')

    attack_techniques: Mapped[list['AttackTechniques']] = relationship('AttackTechniques', back_populates='tactic')
    events: Mapped[list['Events']] = relationship('Events', back_populates='mitre_tactic')


class Experiences(Base):
    __tablename__ = 'experiences'
    __table_args__ = (
        CheckConstraint("lifecycle_state = ANY (ARRAY['draft'::text, 'measurable'::text, 'publishable'::text, 'operational'::text, 'archived'::text])", name='experiences_lifecycle_state_check'),
        CheckConstraint("type = ANY (ARRAY['learn'::text, 'practice'::text, 'assess'::text, 'compete'::text, 'sandbox'::text, 'world'::text])", name='experiences_type_check'),
        CheckConstraint("visibility = ANY (ARRAY['private'::text, 'org'::text, 'public'::text])", name='experiences_visibility_check'),
        ForeignKeyConstraint(['org_id'], ['forgerange.organizations.id'], ondelete='SET NULL', name='fk_experiences_org'),
        ForeignKeyConstraint(['supersedes_experience_id'], ['forgerange.experiences.id'], ondelete='SET NULL', name='experiences_supersedes_fk'),
        PrimaryKeyConstraint('id', name='experiences_pkey'),
        Index('idx_experiences_org', 'org_id'),
        Index('idx_experiences_type', 'type'),
        Index('idx_experiences_visibility', 'visibility'),
        {'schema': 'forgerange'}
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, server_default=text('gen_random_uuid()'))
    type: Mapped[str] = mapped_column(Text, nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    visibility: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'private'::text"))
    always_on: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text('false'))
    metadata_json: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    updated_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    lifecycle_state: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'draft'::text"))
    version: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text('1'))
    description: Mapped[Optional[str]] = mapped_column(Text)
    start_time: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime(True))
    end_time: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime(True))
    recurrence: Mapped[Optional[str]] = mapped_column(Text)
    max_participants: Mapped[Optional[int]] = mapped_column(Integer)
    org_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    scoring_profile_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    supersedes_experience_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    published_at: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime(True))

    org: Mapped[Optional['Organizations']] = relationship('Organizations', back_populates='experiences')
    supersedes_experience: Mapped[Optional['Experiences']] = relationship('Experiences', remote_side=[id], back_populates='supersedes_experience_reverse')
    supersedes_experience_reverse: Mapped[list['Experiences']] = relationship('Experiences', remote_side=[supersedes_experience_id], back_populates='supersedes_experience')
    anchors: Mapped[list['Anchors']] = relationship('Anchors', back_populates='experience')
    experience_dimensions: Mapped[list['ExperienceDimensions']] = relationship('ExperienceDimensions', back_populates='experience')
    experience_frameworks: Mapped[list['ExperienceFrameworks']] = relationship('ExperienceFrameworks', back_populates='experience')
    experience_lifecycle_transitions: Mapped[list['ExperienceLifecycleTransitions']] = relationship('ExperienceLifecycleTransitions', back_populates='experience')
    experience_mode_overlays: Mapped[list['ExperienceModeOverlays']] = relationship('ExperienceModeOverlays', back_populates='experience')
    experience_objectives: Mapped[list['ExperienceObjectives']] = relationship('ExperienceObjectives', back_populates='experience')
    experience_participants: Mapped[list['ExperienceParticipants']] = relationship('ExperienceParticipants', back_populates='experience')
    experience_required_sensors: Mapped[list['ExperienceRequiredSensors']] = relationship('ExperienceRequiredSensors', back_populates='experience')
    experience_sessions: Mapped[list['ExperienceSessions']] = relationship('ExperienceSessions', back_populates='experience')
    target_instances: Mapped[list['TargetInstances']] = relationship('TargetInstances', back_populates='experience')
    experience_assignments: Mapped[list['ExperienceAssignments']] = relationship('ExperienceAssignments', back_populates='experience')
    evidence_records: Mapped[list['EvidenceRecords']] = relationship('EvidenceRecords', back_populates='experience')


class ObjectiveEdges(Base):
    __tablename__ = 'objective_edges'
    __table_args__ = (
        CheckConstraint('min_confidence >= 0::numeric AND min_confidence <= 1::numeric', name='objective_edges_min_confidence_check'),
        CheckConstraint('min_stability >= 0::numeric AND min_stability <= 1::numeric', name='objective_edges_min_stability_check'),
        ForeignKeyConstraint(['from_objective_id'], ['forgerange.objectives.id'], ondelete='CASCADE', name='objective_edge_from_fk'),
        ForeignKeyConstraint(['to_objective_id'], ['forgerange.objectives.id'], ondelete='CASCADE', name='objective_edge_to_fk'),
        PrimaryKeyConstraint('id', name='objective_edges_pkey'),
        UniqueConstraint('from_objective_id', 'to_objective_id', name='objective_edge_unique'),
        {'schema': 'forgerange'}
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, server_default=text('gen_random_uuid()'))
    from_objective_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    to_objective_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    required_dreyfus_level: Mapped[Optional[DreyfusLevel]] = mapped_column(Enum(DreyfusLevel, values_callable=lambda cls: [member.value for member in cls], name='dreyfus_level'))
    min_confidence: Mapped[Optional[decimal.Decimal]] = mapped_column(Numeric)
    min_stability: Mapped[Optional[decimal.Decimal]] = mapped_column(Numeric)
    rationale: Mapped[Optional[str]] = mapped_column(Text)

    from_objective: Mapped['Objectives'] = relationship('Objectives', foreign_keys=[from_objective_id], back_populates='objective_edges_from_objective')
    to_objective: Mapped['Objectives'] = relationship('Objectives', foreign_keys=[to_objective_id], back_populates='objective_edges_to_objective')


class ObjectiveSkillMap(Base):
    __tablename__ = 'objective_skill_map'
    __table_args__ = (
        CheckConstraint('weight >= 0.0 AND weight <= 1.0', name='chk_objective_skill_weight'),
        ForeignKeyConstraint(['objective_id'], ['forgerange.objectives.id'], ondelete='CASCADE', name='objective_skill_map_objective_id_fkey'),
        ForeignKeyConstraint(['skill_id'], ['forgerange.skill_nodes.id'], ondelete='CASCADE', name='objective_skill_map_skill_id_fkey'),
        PrimaryKeyConstraint('objective_id', 'skill_id', name='objective_skill_map_pkey'),
        Index('ix_objective_skill_map_skill', 'skill_id'),
        {'schema': 'forgerange'}
    )

    objective_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    skill_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    weight: Mapped[decimal.Decimal] = mapped_column(Numeric(4, 3), nullable=False, server_default=text('1.000'))
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))

    objective: Mapped['Objectives'] = relationship('Objectives', back_populates='objective_skill_map')
    skill: Mapped['SkillNodes'] = relationship('SkillNodes', back_populates='objective_skill_map')


class ProxmoxVms(Base):
    __tablename__ = 'proxmox_vms'
    __table_args__ = (
        CheckConstraint("role = ANY (ARRAY['unclassified'::text, 'infrastructure'::text, 'participant'::text, 'target'::text, 'sensor'::text])", name='proxmox_vms_role_check'),
        CheckConstraint("vm_type = ANY (ARRAY['qemu'::text, 'lxc'::text])", name='proxmox_vms_vm_type_check'),
        ForeignKeyConstraint(['node_id'], ['forgerange.proxmox_nodes.id'], ondelete='RESTRICT', name='proxmox_vms_node_id_fkey'),
        PrimaryKeyConstraint('id', name='proxmox_vms_pkey'),
        UniqueConstraint('node_id', 'vm_id', 'ct_id', name='proxmox_vms_unique_identity'),
        Index('idx_proxmox_vms_ct_id', 'ct_id'),
        Index('idx_proxmox_vms_node', 'node_id'),
        Index('idx_proxmox_vms_role', 'role'),
        Index('idx_proxmox_vms_vm_id', 'vm_id'),
        {'schema': 'forgerange'}
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, server_default=text('gen_random_uuid()'))
    node_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    vm_type: Mapped[str] = mapped_column(Text, nullable=False)
    role: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'unclassified'::text"))
    is_managed: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text('false'))
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    updated_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    vm_id: Mapped[Optional[int]] = mapped_column(Integer)
    ct_id: Mapped[Optional[int]] = mapped_column(Integer)
    name: Mapped[Optional[str]] = mapped_column(Text)
    hostname: Mapped[Optional[str]] = mapped_column(Text)
    power_state: Mapped[Optional[str]] = mapped_column(Text)
    ip_addresses: Mapped[Optional[list[Any]]] = mapped_column(ARRAY(INET()))
    mac_addresses: Mapped[Optional[list[str]]] = mapped_column(ARRAY(Text()))
    last_seen: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime(True))

    node: Mapped['ProxmoxNodes'] = relationship('ProxmoxNodes', back_populates='proxmox_vms')
    proxmox_target_metadata: Mapped[list['ProxmoxTargetMetadata']] = relationship('ProxmoxTargetMetadata', back_populates='proxmox_vm')
    session_vm_allocations: Mapped[list['SessionVmAllocations']] = relationship('SessionVmAllocations', back_populates='proxmox_vm')


class RemediationRules(Base):
    __tablename__ = 'remediation_rules'
    __table_args__ = (
        ForeignKeyConstraint(['skill_id'], ['forgerange.skill_nodes.id'], ondelete='CASCADE', name='remediation_rules_skill_id_fkey'),
        ForeignKeyConstraint(['target_objective_id'], ['forgerange.objectives.id'], ondelete='SET NULL', name='remediation_rules_target_objective_id_fkey'),
        PrimaryKeyConstraint('id', name='remediation_rules_pkey'),
        {'schema': 'forgerange'}
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, server_default=text('gen_random_uuid()'))
    skill_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    dreyfus_level: Mapped[DreyfusLevel] = mapped_column(Enum(DreyfusLevel, values_callable=lambda cls: [member.value for member in cls], name='dreyfus_level'), nullable=False)
    recommended_action: Mapped[str] = mapped_column(Text, nullable=False)
    rationale: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    target_objective_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)

    skill: Mapped['SkillNodes'] = relationship('SkillNodes', back_populates='remediation_rules')
    target_objective: Mapped[Optional['Objectives']] = relationship('Objectives', back_populates='remediation_rules')


class SensorDimensionSupport(Base):
    __tablename__ = 'sensor_dimension_support'
    __table_args__ = (
        CheckConstraint("role = ANY (ARRAY['primary'::text, 'secondary'::text, 'augmenting'::text])", name='sensor_dimension_role_check'),
        ForeignKeyConstraint(['dimension_key'], ['forgerange.dimensions.key'], ondelete='CASCADE', name='sensor_dimension_support_dimension_key_fkey'),
        ForeignKeyConstraint(['sensor_id'], ['forgerange.sensors.id'], ondelete='CASCADE', name='sensor_dimension_support_sensor_id_fkey'),
        PrimaryKeyConstraint('sensor_id', 'dimension_key', name='sensor_dimension_support_pkey'),
        {'schema': 'forgerange'}
    )

    sensor_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    dimension_key: Mapped[str] = mapped_column(Text, primary_key=True)
    role: Mapped[str] = mapped_column(Text, nullable=False)
    confidence_ceiling: Mapped[float] = mapped_column(Double(53), nullable=False)
    assumptions_json: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))

    dimensions: Mapped['Dimensions'] = relationship('Dimensions', back_populates='sensor_dimension_support')
    sensor: Mapped['Sensors'] = relationship('Sensors', back_populates='sensor_dimension_support')


class SkillEdges(Base):
    __tablename__ = 'skill_edges'
    __table_args__ = (
        ForeignKeyConstraint(['from_skill_id'], ['forgerange.skill_nodes.id'], ondelete='CASCADE', name='skill_edges_from_skill_id_fkey'),
        ForeignKeyConstraint(['to_skill_id'], ['forgerange.skill_nodes.id'], ondelete='CASCADE', name='skill_edges_to_skill_id_fkey'),
        PrimaryKeyConstraint('from_skill_id', 'to_skill_id', 'edge_type', name='skill_edges_pkey'),
        Index('ix_skill_edges_from', 'from_skill_id'),
        Index('ix_skill_edges_to', 'to_skill_id'),
        {'schema': 'forgerange'}
    )

    from_skill_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    to_skill_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    edge_type: Mapped[SkillEdgeType] = mapped_column(Enum(SkillEdgeType, values_callable=lambda cls: [member.value for member in cls], name='skill_edge_type'), primary_key=True)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    weight: Mapped[Optional[decimal.Decimal]] = mapped_column(Numeric(4, 3))

    from_skill: Mapped['SkillNodes'] = relationship('SkillNodes', foreign_keys=[from_skill_id], back_populates='skill_edges_from_skill')
    to_skill: Mapped['SkillNodes'] = relationship('SkillNodes', foreign_keys=[to_skill_id], back_populates='skill_edges_to_skill')


class SkillRules(Base):
    __tablename__ = 'skill_rules'
    __table_args__ = (
        CheckConstraint("dreyfus_level = ANY (ARRAY['novice'::text, 'advanced_beginner'::text, 'competent'::text, 'proficient'::text, 'expert'::text])", name='skill_rules_dreyfus_level_check'),
        CheckConstraint("rule_type = ANY (ARRAY['threshold'::text, 'pattern'::text])", name='skill_rules_rule_type_check'),
        ForeignKeyConstraint(['skill_id'], ['forgerange.skills.id'], ondelete='CASCADE', name='skill_rules_skill_id_fkey'),
        PrimaryKeyConstraint('id', name='skill_rules_pkey'),
        UniqueConstraint('skill_id', 'dreyfus_level', 'rule_type', name='skill_rules_skill_id_dreyfus_level_rule_type_key'),
        {'schema': 'forgerange'}
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, server_default=text('gen_random_uuid()'))
    skill_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    dreyfus_level: Mapped[str] = mapped_column(Text, nullable=False)
    rule_type: Mapped[str] = mapped_column(Text, nullable=False)
    rule_definition: Mapped[dict] = mapped_column(JSONB, nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))

    skill: Mapped['Skills'] = relationship('Skills', back_populates='skill_rules')


class TargetCves(Base):
    __tablename__ = 'target_cves'
    __table_args__ = (
        ForeignKeyConstraint(['cve_id'], ['forgerange.cves.id'], ondelete='CASCADE', name='target_cves_cve_id_fkey'),
        PrimaryKeyConstraint('id', name='target_cves_pkey'),
        UniqueConstraint('target_id', 'cve_id', name='uq_target_cve'),
        Index('idx_target_cves_cve', 'cve_id'),
        Index('idx_target_cves_target', 'target_id'),
        {'schema': 'forgerange'}
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, server_default=text('gen_random_uuid()'))
    target_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    cve_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    notes: Mapped[Optional[str]] = mapped_column(Text)

    cve: Mapped['Cves'] = relationship('Cves', back_populates='target_cves')


class TargetIndustries(Base):
    __tablename__ = 'target_industries'
    __table_args__ = (
        ForeignKeyConstraint(['industry_id'], ['forgerange.industries.id'], ondelete='CASCADE', name='target_industries_industry_id_fkey'),
        PrimaryKeyConstraint('id', name='target_industries_pkey'),
        UniqueConstraint('target_id', 'industry_id', name='uq_target_industry'),
        Index('idx_target_industries_industry', 'industry_id'),
        Index('idx_target_industries_target', 'target_id'),
        {'schema': 'forgerange'}
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, server_default=text('gen_random_uuid()'))
    target_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    industry_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)

    industry: Mapped['Industries'] = relationship('Industries', back_populates='target_industries')


class TargetServices(Base):
    __tablename__ = 'target_services'
    __table_args__ = (
        ForeignKeyConstraint(['service_id'], ['forgerange.services.id'], ondelete='RESTRICT', name='target_services_service_id_fkey'),
        PrimaryKeyConstraint('id', name='target_services_pkey'),
        UniqueConstraint('target_id', 'service_id', 'port', name='uq_target_service'),
        Index('idx_target_services_service', 'service_id'),
        Index('idx_target_services_target', 'target_id'),
        {'schema': 'forgerange'}
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, server_default=text('gen_random_uuid()'))
    target_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    service_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    port: Mapped[Optional[int]] = mapped_column(Integer)
    metadata_json: Mapped[Optional[dict]] = mapped_column(JSONB)

    service: Mapped['Services'] = relationship('Services', back_populates='target_services')


class Teams(Base):
    __tablename__ = 'teams'
    __table_args__ = (
        ForeignKeyConstraint(['org_id'], ['forgerange.organizations.id'], ondelete='SET NULL', name='teams_org_id_fkey'),
        PrimaryKeyConstraint('id', name='teams_pkey'),
        {'schema': 'forgerange'}
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, server_default=text('gen_random_uuid()'))
    name: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime(True), server_default=text('now()'))
    org_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    logo_url: Mapped[Optional[str]] = mapped_column(Text)
    color: Mapped[Optional[str]] = mapped_column(Text)

    org: Mapped[Optional['Organizations']] = relationship('Organizations', back_populates='teams')
    participants: Mapped[list['Participants']] = relationship('Participants', back_populates='team')
    team_members: Mapped[list['TeamMembers']] = relationship('TeamMembers', back_populates='team')
    events_log: Mapped[list['EventsLog']] = relationship('EventsLog', back_populates='team')


class Users(Base):
    __tablename__ = 'users'
    __table_args__ = (
        CheckConstraint("role = ANY (ARRAY['observer'::text, 'player'::text, 'instructor'::text, 'admin'::text, 'super_admin'::text])", name='users_role_check'),
        ForeignKeyConstraint(['org_id'], ['forgerange.organizations.id'], ondelete='SET NULL', name='users_org_id_fkey'),
        PrimaryKeyConstraint('id', name='users_pkey'),
        UniqueConstraint('email', name='users_email_key'),
        UniqueConstraint('username', name='users_username_key'),
        {'schema': 'forgerange'}
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, server_default=text('gen_random_uuid()'))
    username: Mapped[str] = mapped_column(Text, nullable=False)
    email: Mapped[Optional[str]] = mapped_column(Text)
    password_hash: Mapped[Optional[str]] = mapped_column(Text)
    role: Mapped[Optional[str]] = mapped_column(Text, server_default=text("'player'::text"))
    created_at: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime(True), server_default=text('now()'))
    updated_at: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime(True), server_default=text('now()'))
    org_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    avatar_variant: Mapped[Optional[str]] = mapped_column(String)
    avatar_color: Mapped[Optional[str]] = mapped_column(Text)
    platform_roles: Mapped[Optional[list[str]]] = mapped_column(ARRAY(Text()), server_default=text("ARRAY['player'::text]"))

    org: Mapped[Optional['Organizations']] = relationship('Organizations', back_populates='users')
    experience_lifecycle_transitions: Mapped[list['ExperienceLifecycleTransitions']] = relationship('ExperienceLifecycleTransitions', back_populates='actor_user')
    participants: Mapped[list['Participants']] = relationship('Participants', back_populates='user')
    team_members: Mapped[list['TeamMembers']] = relationship('TeamMembers', back_populates='user')
    events_log: Mapped[list['EventsLog']] = relationship('EventsLog', back_populates='user')


class AttackTechniques(Base):
    __tablename__ = 'attack_techniques'
    __table_args__ = (
        ForeignKeyConstraint(['tactic_id'], ['mitre.attack_tactics.id'], name='attack_techniques_tactic_id_fkey'),
        PrimaryKeyConstraint('id', name='attack_techniques_pkey'),
        UniqueConstraint('domain', 'external_id', name='attack_techniques_domain_external_id_key'),
        Index('idx_mitre_attack_techniques_domain', 'domain'),
        {'schema': 'mitre'}
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, server_default=text('gen_random_uuid()'))
    external_id: Mapped[Optional[str]] = mapped_column(Text)
    name: Mapped[Optional[str]] = mapped_column(Text)
    description: Mapped[Optional[str]] = mapped_column(Text)
    tactic_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    platforms: Mapped[Optional[list[str]]] = mapped_column(ARRAY(Text()))
    detection: Mapped[Optional[str]] = mapped_column(Text)
    is_subtechnique: Mapped[Optional[bool]] = mapped_column(Boolean, server_default=text('false'))
    parent_external_id: Mapped[Optional[str]] = mapped_column(Text)
    created_at: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime(True), server_default=text('now()'))
    domain: Mapped[Optional[str]] = mapped_column(Text, comment='Domain label for technique (enterprise|ics|mobile)')

    tactic: Mapped[Optional['AttackTactics']] = relationship('AttackTactics', back_populates='attack_techniques')
    events: Mapped[list['Events']] = relationship('Events', back_populates='mitre_technique')


class Anchors(Base):
    __tablename__ = 'anchors'
    __table_args__ = (
        ForeignKeyConstraint(['dimension_key'], ['forgerange.dimensions.key'], ondelete='SET NULL', name='anchors_dimension_fk'),
        ForeignKeyConstraint(['experience_id'], ['forgerange.experiences.id'], ondelete='CASCADE', name='anchors_experience_id_fkey'),
        ForeignKeyConstraint(['framework_id'], ['forgerange.frameworks.id'], ondelete='SET NULL', name='anchors_framework_fk'),
        PrimaryKeyConstraint('id', name='anchors_pkey1'),
        UniqueConstraint('experience_id', 'key', name='anchors_experience_id_key_key'),
        {'schema': 'forgerange'}
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, server_default=text('gen_random_uuid()'))
    experience_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    key: Mapped[str] = mapped_column(Text, nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text('true'))
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    assertion_semantics: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    description: Mapped[Optional[str]] = mapped_column(Text)
    framework_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    dimension_key: Mapped[Optional[str]] = mapped_column(Text)

    dimensions: Mapped[Optional['Dimensions']] = relationship('Dimensions', back_populates='anchors')
    experience: Mapped['Experiences'] = relationship('Experiences', back_populates='anchors')
    framework: Mapped[Optional['Frameworks']] = relationship('Frameworks', back_populates='anchors')
    anchor_context_requirements: Mapped[list['AnchorContextRequirements']] = relationship('AnchorContextRequirements', back_populates='anchor')
    experience_required_sensors: Mapped[list['ExperienceRequiredSensors']] = relationship('ExperienceRequiredSensors', back_populates='anchor')
    anchor_rules: Mapped[list['AnchorRules']] = relationship('AnchorRules', back_populates='anchor')
    anchor_awards: Mapped[list['AnchorAwards']] = relationship('AnchorAwards', back_populates='anchor')


class Events(Base):
    __tablename__ = 'events'
    __table_args__ = (
        CheckConstraint("phase = ANY (ARRAY['PreReg'::text, 'Reg'::text, 'Prep'::text, 'Active'::text, 'Pause'::text, 'Reporting'::text, 'Archive'::text])", name='events_phase_check'),
        ForeignKeyConstraint(['mitre_tactic_id'], ['mitre.attack_tactics.id'], name='events_mitre_tactic_id_fkey'),
        ForeignKeyConstraint(['mitre_technique_id'], ['mitre.attack_techniques.id'], name='events_mitre_technique_id_fkey'),
        PrimaryKeyConstraint('id', name='events_pkey'),
        {'schema': 'forgerange'}
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, server_default=text('gen_random_uuid()'))
    name: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text)
    start_time: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime(True))
    end_time: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime(True))
    phase: Mapped[Optional[str]] = mapped_column(Text)
    created_at: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime(True), server_default=text('now()'))
    mitre_technique_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid, comment='MITRE ATT&CK technique reflected by this event')
    mitre_tactic_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid, comment='MITRE ATT&CK tactic reflected by this event')
    is_active: Mapped[Optional[bool]] = mapped_column(Boolean, server_default=text('false'))

    mitre_tactic: Mapped[Optional['AttackTactics']] = relationship('AttackTactics', back_populates='events')
    mitre_technique: Mapped[Optional['AttackTechniques']] = relationship('AttackTechniques', back_populates='events')
    events_log: Mapped[list['EventsLog']] = relationship('EventsLog', back_populates='event')


class ExperienceDimensions(Base):
    __tablename__ = 'experience_dimensions'
    __table_args__ = (
        ForeignKeyConstraint(['dimension_key'], ['forgerange.dimensions.key'], ondelete='CASCADE', name='experience_dimensions_dimension_key_fkey'),
        ForeignKeyConstraint(['experience_id'], ['forgerange.experiences.id'], ondelete='CASCADE', name='experience_dimensions_experience_id_fkey'),
        PrimaryKeyConstraint('experience_id', 'dimension_key', name='experience_dimensions_pkey'),
        {'schema': 'forgerange'}
    )

    experience_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    dimension_key: Mapped[str] = mapped_column(Text, primary_key=True)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text('true'))
    expected_confidence_min: Mapped[Optional[float]] = mapped_column(Double(53))
    notes: Mapped[Optional[str]] = mapped_column(Text)

    dimensions: Mapped['Dimensions'] = relationship('Dimensions', back_populates='experience_dimensions')
    experience: Mapped['Experiences'] = relationship('Experiences', back_populates='experience_dimensions')


class ExperienceFrameworks(Base):
    __tablename__ = 'experience_frameworks'
    __table_args__ = (
        ForeignKeyConstraint(['experience_id'], ['forgerange.experiences.id'], ondelete='CASCADE', name='experience_frameworks_experience_id_fkey'),
        ForeignKeyConstraint(['framework_id'], ['forgerange.frameworks.id'], ondelete='CASCADE', name='experience_frameworks_framework_id_fkey'),
        PrimaryKeyConstraint('experience_id', 'framework_id', name='experience_frameworks_pkey'),
        {'schema': 'forgerange'}
    )

    experience_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    framework_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    is_primary: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text('false'))
    notes: Mapped[Optional[str]] = mapped_column(Text)

    experience: Mapped['Experiences'] = relationship('Experiences', back_populates='experience_frameworks')
    framework: Mapped['Frameworks'] = relationship('Frameworks', back_populates='experience_frameworks')


class ExperienceLifecycleTransitions(Base):
    __tablename__ = 'experience_lifecycle_transitions'
    __table_args__ = (
        ForeignKeyConstraint(['actor_org_id'], ['forgerange.organizations.id'], name='experience_lifecycle_transitions_actor_org_id_fkey'),
        ForeignKeyConstraint(['actor_user_id'], ['forgerange.users.id'], name='experience_lifecycle_transitions_actor_user_id_fkey'),
        ForeignKeyConstraint(['experience_id'], ['forgerange.experiences.id'], ondelete='CASCADE', name='experience_lifecycle_transitions_experience_id_fkey'),
        PrimaryKeyConstraint('id', name='experience_lifecycle_transitions_pkey'),
        Index('ix_experience_transitions_experience_time', 'experience_id', 'occurred_at'),
        Index('ux_experience_transition_request', 'experience_id', 'request_id', postgresql_where='(request_id IS NOT NULL)', unique=True),
        {'schema': 'forgerange'}
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    experience_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    from_state: Mapped[str] = mapped_column(Text, nullable=False)
    to_state: Mapped[str] = mapped_column(Text, nullable=False)
    actor_user_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    actor_org_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    occurred_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    reason: Mapped[Optional[str]] = mapped_column(Text)
    request_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)

    actor_org: Mapped['Organizations'] = relationship('Organizations', back_populates='experience_lifecycle_transitions')
    actor_user: Mapped['Users'] = relationship('Users', back_populates='experience_lifecycle_transitions')
    experience: Mapped['Experiences'] = relationship('Experiences', back_populates='experience_lifecycle_transitions')


class ExperienceModeOverlays(Base):
    __tablename__ = 'experience_mode_overlays'
    __table_args__ = (
        ForeignKeyConstraint(['experience_id'], ['forgerange.experiences.id'], ondelete='CASCADE', name='experience_mode_overlays_experience_id_fkey'),
        ForeignKeyConstraint(['mode_overlay_id'], ['forgerange.mode_overlays.id'], ondelete='CASCADE', name='experience_mode_overlays_mode_overlay_id_fkey'),
        PrimaryKeyConstraint('experience_id', 'mode_overlay_id', name='experience_mode_overlays_pkey'),
        {'schema': 'forgerange'}
    )

    experience_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    mode_overlay_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    is_default: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text('false'))

    experience: Mapped['Experiences'] = relationship('Experiences', back_populates='experience_mode_overlays')
    mode_overlay: Mapped['ModeOverlays'] = relationship('ModeOverlays', back_populates='experience_mode_overlays')


class ExperienceObjectives(Base):
    __tablename__ = 'experience_objectives'
    __table_args__ = (
        ForeignKeyConstraint(['experience_id'], ['forgerange.experiences.id'], ondelete='CASCADE', name='experience_objectives_experience_fk'),
        ForeignKeyConstraint(['objective_id'], ['forgerange.objectives.id'], ondelete='CASCADE', name='experience_objectives_objective_fk'),
        PrimaryKeyConstraint('id', name='experience_objectives_pkey'),
        UniqueConstraint('experience_id', 'objective_id', name='experience_objectives_unique'),
        {'schema': 'forgerange'}
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, server_default=text('gen_random_uuid()'))
    experience_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    objective_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    is_required: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text('true'))
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    sequence_order: Mapped[Optional[int]] = mapped_column(Integer)

    experience: Mapped['Experiences'] = relationship('Experiences', back_populates='experience_objectives')
    objective: Mapped['Objectives'] = relationship('Objectives', back_populates='experience_objectives')


class Participants(Base):
    __tablename__ = 'participants'
    __table_args__ = (
        CheckConstraint("type = ANY (ARRAY['user'::text, 'team'::text, 'org-npc'::text])", name='participants_type_check'),
        ForeignKeyConstraint(['org_id'], ['forgerange.organizations.id'], ondelete='SET NULL', name='fk_participant_org'),
        ForeignKeyConstraint(['team_id'], ['forgerange.teams.id'], ondelete='SET NULL', name='fk_participant_team'),
        ForeignKeyConstraint(['user_id'], ['forgerange.users.id'], ondelete='SET NULL', name='fk_participant_user'),
        PrimaryKeyConstraint('id', name='participants_pkey'),
        {'schema': 'forgerange'}
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, server_default=text('gen_random_uuid()'))
    type: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    user_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    team_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    org_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)

    org: Mapped[Optional['Organizations']] = relationship('Organizations', back_populates='participants')
    team: Mapped[Optional['Teams']] = relationship('Teams', back_populates='participants')
    user: Mapped[Optional['Users']] = relationship('Users', back_populates='participants')
    experience_participants: Mapped[list['ExperienceParticipants']] = relationship('ExperienceParticipants', back_populates='participant')
    experience_sessions: Mapped['ExperienceSessions'] = relationship('ExperienceSessions', uselist=False, back_populates='participant')
    skill_assertions: Mapped[list['SkillAssertions']] = relationship('SkillAssertions', back_populates='participant')
    skill_progress_state: Mapped[list['SkillProgressState']] = relationship('SkillProgressState', back_populates='participant')
    target_instances: Mapped[list['TargetInstances']] = relationship('TargetInstances', back_populates='participant')
    experience_assignments: Mapped[list['ExperienceAssignments']] = relationship('ExperienceAssignments', back_populates='participant')
    evidence_records: Mapped[list['EvidenceRecords']] = relationship('EvidenceRecords', back_populates='participant')
    anchor_award_proposals: Mapped[list['AnchorAwardProposals']] = relationship('AnchorAwardProposals', back_populates='participant')
    anchor_awards: Mapped[list['AnchorAwards']] = relationship('AnchorAwards', back_populates='participant')


class ProxmoxTargetMetadata(Base):
    __tablename__ = 'proxmox_target_metadata'
    __table_args__ = (
        CheckConstraint('proxmox_vm_id IS NOT NULL', name='proxmox_target_metadata_requires_vm'),
        CheckConstraint('proxmox_vm_id IS NOT NULL', name='proxmox_target_requires_vm'),
        ForeignKeyConstraint(['proxmox_vm_id'], ['forgerange.proxmox_vms.id'], ondelete='RESTRICT', name='proxmox_target_metadata_vm_fk'),
        PrimaryKeyConstraint('id', name='proxmox_target_metadata_pkey'),
        UniqueConstraint('target_id', name='proxmox_target_metadata_target_id_key'),
        {'schema': 'forgerange'}
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, server_default=text('gen_random_uuid()'))
    target_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    updated_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    last_refresh: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime(True))
    proxmox_vm_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)

    proxmox_vm: Mapped[Optional['ProxmoxVms']] = relationship('ProxmoxVms', back_populates='proxmox_target_metadata')


class TeamMembers(Base):
    __tablename__ = 'team_members'
    __table_args__ = (
        ForeignKeyConstraint(['team_id'], ['forgerange.teams.id'], ondelete='CASCADE', name='team_members_team_id_fkey'),
        ForeignKeyConstraint(['team_role_id'], ['forgerange.team_roles.id'], ondelete='SET NULL', name='team_members_team_role_id_fkey'),
        ForeignKeyConstraint(['user_id'], ['forgerange.users.id'], ondelete='CASCADE', name='team_members_user_id_fkey'),
        PrimaryKeyConstraint('id', name='team_members_pkey'),
        Index('idx_team_members_role_id', 'team_role_id'),
        Index('idx_team_members_team_id', 'team_id'),
        Index('idx_team_members_user_id', 'user_id'),
        {'schema': 'forgerange'}
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, server_default=text('gen_random_uuid()'))
    team_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    joined_at: Mapped[datetime.datetime] = mapped_column(DateTime, nullable=False, server_default=text('now()'))
    team_role_id: Mapped[Optional[int]] = mapped_column(Integer)

    team: Mapped['Teams'] = relationship('Teams', back_populates='team_members')
    team_role: Mapped[Optional['TeamRoles']] = relationship('TeamRoles', back_populates='team_members')
    user: Mapped['Users'] = relationship('Users', back_populates='team_members')


class AnchorContextRequirements(Base):
    __tablename__ = 'anchor_context_requirements'
    __table_args__ = (
        CheckConstraint("dreyfus_level = ANY (ARRAY['novice'::text, 'advanced_beginner'::text, 'competent'::text, 'proficient'::text, 'expert'::text])", name='anchor_context_requirements_dreyfus_level_check'),
        ForeignKeyConstraint(['anchor_id'], ['forgerange.anchors.id'], ondelete='CASCADE', name='anchor_context_requirements_anchor_id_fkey'),
        ForeignKeyConstraint(['skill_id'], ['forgerange.skills.id'], ondelete='CASCADE', name='anchor_context_requirements_skill_id_fkey'),
        PrimaryKeyConstraint('id', name='anchor_context_requirements_pkey'),
        UniqueConstraint('anchor_id', 'skill_id', 'dreyfus_level', name='anchor_context_requirements_anchor_id_skill_id_dreyfus_leve_key'),
        {'schema': 'forgerange'}
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, server_default=text('gen_random_uuid()'))
    anchor_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    skill_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    dreyfus_level: Mapped[str] = mapped_column(Text, nullable=False)
    min_instruction_scaffolding: Mapped[str] = mapped_column(Text, nullable=False)
    min_environment_ambiguity: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))

    anchor: Mapped['Anchors'] = relationship('Anchors', back_populates='anchor_context_requirements')
    skill: Mapped['Skills'] = relationship('Skills', back_populates='anchor_context_requirements')


class EventsLog(Base):
    __tablename__ = 'events_log'
    __table_args__ = (
        ForeignKeyConstraint(['event_id'], ['forgerange.events.id'], ondelete='CASCADE', name='events_log_event_id_fkey'),
        ForeignKeyConstraint(['team_id'], ['forgerange.teams.id'], ondelete='SET NULL', name='events_log_team_id_fkey'),
        ForeignKeyConstraint(['user_id'], ['forgerange.users.id'], ondelete='SET NULL', name='events_log_user_id_fkey'),
        PrimaryKeyConstraint('id', name='events_log_pkey'),
        {'schema': 'forgerange'}
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    score_delta: Mapped[int] = mapped_column(Integer, nullable=False)
    timestamp: Mapped[datetime.datetime] = mapped_column(DateTime, nullable=False)
    user_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    team_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    event_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    anchor_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    action: Mapped[Optional[str]] = mapped_column(Text)
    evidence: Mapped[Optional[str]] = mapped_column(Text)

    event: Mapped[Optional['Events']] = relationship('Events', back_populates='events_log')
    team: Mapped[Optional['Teams']] = relationship('Teams', back_populates='events_log')
    user: Mapped[Optional['Users']] = relationship('Users', back_populates='events_log')


class ExperienceParticipants(Base):
    __tablename__ = 'experience_participants'
    __table_args__ = (
        CheckConstraint("role = ANY (ARRAY['player'::text, 'observer'::text, 'gm'::text, 'instructor'::text])", name='experience_participants_role_check'),
        ForeignKeyConstraint(['experience_id'], ['forgerange.experiences.id'], ondelete='CASCADE', name='fk_exp_part_experience'),
        ForeignKeyConstraint(['participant_id'], ['forgerange.participants.id'], ondelete='CASCADE', name='fk_exp_part_participant'),
        PrimaryKeyConstraint('id', name='experience_participants_pkey'),
        Index('idx_exp_part_experience', 'experience_id'),
        Index('idx_exp_part_participant', 'participant_id'),
        {'schema': 'forgerange'}
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, server_default=text('gen_random_uuid()'))
    experience_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    participant_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    role: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'player'::text"))
    joined_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    left_at: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime(True))

    experience: Mapped['Experiences'] = relationship('Experiences', back_populates='experience_participants')
    participant: Mapped['Participants'] = relationship('Participants', back_populates='experience_participants')


class ExperienceRequiredSensors(Base):
    __tablename__ = 'experience_required_sensors'
    __table_args__ = (
        ForeignKeyConstraint(['anchor_id'], ['forgerange.anchors.id'], ondelete='SET NULL', name='experience_required_sensors_anchor_id_fkey'),
        ForeignKeyConstraint(['dimension_key'], ['forgerange.dimensions.key'], ondelete='SET NULL', name='experience_required_sensors_dimension_key_fkey'),
        ForeignKeyConstraint(['experience_id'], ['forgerange.experiences.id'], ondelete='CASCADE', name='experience_required_sensors_experience_id_fkey'),
        ForeignKeyConstraint(['sensor_id'], ['forgerange.sensors.id'], ondelete='CASCADE', name='experience_required_sensors_sensor_id_fkey'),
        PrimaryKeyConstraint('experience_id', 'sensor_id', name='experience_required_sensors_pkey'),
        {'schema': 'forgerange'}
    )

    experience_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    sensor_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    required: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text('true'))
    dimension_key: Mapped[Optional[str]] = mapped_column(Text)
    anchor_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    notes: Mapped[Optional[str]] = mapped_column(Text)

    anchor: Mapped[Optional['Anchors']] = relationship('Anchors', back_populates='experience_required_sensors')
    dimensions: Mapped[Optional['Dimensions']] = relationship('Dimensions', back_populates='experience_required_sensors')
    experience: Mapped['Experiences'] = relationship('Experiences', back_populates='experience_required_sensors')
    sensor: Mapped['Sensors'] = relationship('Sensors', back_populates='experience_required_sensors')


class ExperienceSessions(Base):
    __tablename__ = 'experience_sessions'
    __table_args__ = (
        CheckConstraint("state = ANY (ARRAY['starting'::text, 'running'::text, 'stopping'::text, 'stopped'::text, 'error'::text])", name='experience_sessions_state_check'),
        ForeignKeyConstraint(['experience_id'], ['forgerange.experiences.id'], ondelete='CASCADE', name='experience_sessions_experience_id_fkey'),
        ForeignKeyConstraint(['participant_id'], ['forgerange.participants.id'], ondelete='CASCADE', name='experience_sessions_participant_id_fkey'),
        ForeignKeyConstraint(['proxmox_node_id'], ['forgerange.proxmox_nodes.id'], name='experience_sessions_proxmox_node_id_fkey'),
        PrimaryKeyConstraint('id', name='experience_sessions_pkey'),
        UniqueConstraint('participant_id', name='experience_sessions_participant_id_key'),
        {'schema': 'forgerange'}
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, server_default=text('gen_random_uuid()'))
    experience_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    participant_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    state: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    proxmox_node_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    started_at: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime(True))
    ended_at: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime(True))

    experience: Mapped['Experiences'] = relationship('Experiences', back_populates='experience_sessions')
    participant: Mapped['Participants'] = relationship('Participants', back_populates='experience_sessions')
    proxmox_node: Mapped[Optional['ProxmoxNodes']] = relationship('ProxmoxNodes', back_populates='experience_sessions')
    network_bridges: Mapped[list['NetworkBridges']] = relationship('NetworkBridges', back_populates='allocated_session')
    session_vm_allocations: Mapped[list['SessionVmAllocations']] = relationship('SessionVmAllocations', back_populates='session')


class SkillAssertions(Base):
    __tablename__ = 'skill_assertions'
    __table_args__ = (
        CheckConstraint("dreyfus_level = ANY (ARRAY['novice'::text, 'advanced_beginner'::text, 'competent'::text, 'proficient'::text, 'expert'::text])", name='skill_assertions_dreyfus_level_check'),
        ForeignKeyConstraint(['participant_id'], ['forgerange.participants.id'], ondelete='CASCADE', name='skill_assertions_participant_id_fkey'),
        ForeignKeyConstraint(['skill_id'], ['forgerange.skills.id'], ondelete='CASCADE', name='skill_assertions_skill_id_fkey'),
        PrimaryKeyConstraint('id', name='skill_assertions_pkey'),
        UniqueConstraint('participant_id', 'skill_id', 'dreyfus_level', name='skill_assertions_participant_id_skill_id_dreyfus_level_key'),
        {'schema': 'forgerange'}
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, server_default=text('gen_random_uuid()'))
    participant_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    skill_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    dreyfus_level: Mapped[str] = mapped_column(Text, nullable=False)
    asserted_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    basis: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))

    participant: Mapped['Participants'] = relationship('Participants', back_populates='skill_assertions')
    skill: Mapped['Skills'] = relationship('Skills', back_populates='skill_assertions')


class SkillProgressState(Base):
    __tablename__ = 'skill_progress_state'
    __table_args__ = (
        ForeignKeyConstraint(['participant_id'], ['forgerange.participants.id'], ondelete='CASCADE', name='skill_progress_state_participant_id_fkey'),
        ForeignKeyConstraint(['skill_id'], ['forgerange.skills.id'], ondelete='CASCADE', name='skill_progress_state_skill_id_fkey'),
        PrimaryKeyConstraint('participant_id', 'skill_id', name='skill_progress_state_pkey'),
        {'schema': 'forgerange'}
    )

    participant_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    skill_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    highest_eligible_level: Mapped[str] = mapped_column(Text, nullable=False)
    last_evaluated_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))

    participant: Mapped['Participants'] = relationship('Participants', back_populates='skill_progress_state')
    skill: Mapped['Skills'] = relationship('Skills', back_populates='skill_progress_state')


class TargetInstances(Base):
    __tablename__ = 'target_instances'
    __table_args__ = (
        CheckConstraint("reset_policy = ANY (ARRAY['never'::text, 'daily'::text, 'on-experience-end'::text, 'on-demand'::text])", name='target_instances_reset_policy_check'),
        CheckConstraint("state = ANY (ARRAY['pending'::text, 'running'::text, 'stopped'::text, 'error'::text])", name='target_instances_state_check'),
        ForeignKeyConstraint(['experience_id'], ['forgerange.experiences.id'], ondelete='SET NULL', name='fk_target_instances_experience'),
        ForeignKeyConstraint(['participant_id'], ['forgerange.participants.id'], ondelete='SET NULL', name='fk_target_instances_participant'),
        ForeignKeyConstraint(['target_id'], ['forgerange.targets.id'], ondelete='CASCADE', name='fk_target_instances_target'),
        PrimaryKeyConstraint('id', name='target_instances_pkey'),
        Index('idx_target_instances_experience', 'experience_id'),
        Index('idx_target_instances_participant', 'participant_id'),
        Index('idx_target_instances_state', 'state'),
        {'schema': 'forgerange'}
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, server_default=text('gen_random_uuid()'))
    target_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    state: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'pending'::text"))
    is_persistent: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text('false'))
    reset_policy: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'never'::text"))
    metadata_json: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    experience_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    participant_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    ip_address: Mapped[Optional[Any]] = mapped_column(INET)
    hostname: Mapped[Optional[str]] = mapped_column(Text)
    infra_ref: Mapped[Optional[str]] = mapped_column(Text)
    last_reset_at: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime(True))
    destroyed_at: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime(True))

    experience: Mapped[Optional['Experiences']] = relationship('Experiences', back_populates='target_instances')
    participant: Mapped[Optional['Participants']] = relationship('Participants', back_populates='target_instances')
    target: Mapped['Targets'] = relationship('Targets', back_populates='target_instances')
    anchor_rules: Mapped[list['AnchorRules']] = relationship('AnchorRules', back_populates='target_instance')
    evidence_events: Mapped[list['EvidenceEvents']] = relationship('EvidenceEvents', back_populates='target_instance')
    experience_assignments: Mapped[list['ExperienceAssignments']] = relationship('ExperienceAssignments', back_populates='target_instance')
    evidence_records: Mapped[list['EvidenceRecords']] = relationship('EvidenceRecords', back_populates='target_instance')


class AnchorRules(Base):
    __tablename__ = 'anchor_rules'
    __table_args__ = (
        ForeignKeyConstraint(['anchor_id'], ['forgerange.anchors.id'], ondelete='CASCADE', name='anchor_rules_anchor_id_fkey'),
        ForeignKeyConstraint(['target_instance_id'], ['forgerange.target_instances.id'], ondelete='SET NULL', name='anchor_rules_target_instance_id_fkey'),
        PrimaryKeyConstraint('id', name='anchor_rules_pkey'),
        Index('ix_anchor_rules_anchor', 'anchor_id'),
        Index('ix_anchor_rules_target', 'target_instance_id'),
        {'schema': 'forgerange'}
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, server_default=text('gen_random_uuid()'))
    anchor_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    require_target_instance_id: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text('false'))
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    match_verb_iri: Mapped[Optional[str]] = mapped_column(Text)
    match_object_iri_prefix: Mapped[Optional[str]] = mapped_column(Text)
    target_instance_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)

    anchor: Mapped['Anchors'] = relationship('Anchors', back_populates='anchor_rules')
    target_instance: Mapped[Optional['TargetInstances']] = relationship('TargetInstances', back_populates='anchor_rules')


class EvidenceEvents(Base):
    __tablename__ = 'evidence_events'
    __table_args__ = (
        ForeignKeyConstraint(['objective_id'], ['forgerange.objectives.id'], ondelete='SET NULL', name='evidence_events_objective_id_fkey'),
        ForeignKeyConstraint(['sensor_id'], ['forgerange.sensors.id'], ondelete='SET NULL', name='evidence_events_sensor_fk'),
        ForeignKeyConstraint(['skill_id'], ['forgerange.skill_nodes.id'], ondelete='SET NULL', name='evidence_events_skill_id_fkey'),
        ForeignKeyConstraint(['target_instance_id'], ['forgerange.target_instances.id'], ondelete='SET NULL', name='evidence_events_target_instance_id_fkey'),
        PrimaryKeyConstraint('id', name='evidence_events_pkey'),
        Index('ix_evidence_events_actor', 'actor_type', 'actor_id'),
        Index('ix_evidence_events_object', 'object_type', 'object_id'),
        Index('ix_evidence_events_objective', 'objective_id'),
        Index('ix_evidence_events_skill', 'skill_id'),
        Index('ix_evidence_events_target_instance', 'target_instance_id'),
        Index('ix_evidence_events_time', 'occurred_at'),
        {'schema': 'forgerange'}
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, server_default=text('gen_random_uuid()'))
    occurred_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    actor_type: Mapped[EvidenceActorType] = mapped_column(Enum(EvidenceActorType, values_callable=lambda cls: [member.value for member in cls], name='evidence_actor_type'), nullable=False)
    verb: Mapped[str] = mapped_column(Text, nullable=False)
    object_type: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    actor_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    object_id: Mapped[Optional[str]] = mapped_column(Text)
    objective_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    skill_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    target_instance_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    context_json: Mapped[Optional[dict]] = mapped_column(JSONB)
    result_json: Mapped[Optional[dict]] = mapped_column(JSONB)
    evidence_json: Mapped[Optional[dict]] = mapped_column(JSONB)
    sensitivity: Mapped[Optional[str]] = mapped_column(Text, server_default=text("'low'::text"))
    sensor_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)

    objective: Mapped[Optional['Objectives']] = relationship('Objectives', back_populates='evidence_events')
    sensor: Mapped[Optional['Sensors']] = relationship('Sensors', back_populates='evidence_events')
    skill: Mapped[Optional['SkillNodes']] = relationship('SkillNodes', back_populates='evidence_events')
    target_instance: Mapped[Optional['TargetInstances']] = relationship('TargetInstances', back_populates='evidence_events')


class ExperienceAssignments(Base):
    __tablename__ = 'experience_assignments'
    __table_args__ = (
        CheckConstraint("permission = ANY (ARRAY['owner'::text, 'rw'::text, 'ro'::text, 'attack-only'::text, 'observe'::text])", name='experience_assignments_permission_check'),
        ForeignKeyConstraint(['experience_id'], ['forgerange.experiences.id'], ondelete='CASCADE', name='fk_exp_assign_experience'),
        ForeignKeyConstraint(['participant_id'], ['forgerange.participants.id'], ondelete='CASCADE', name='fk_exp_assign_participant'),
        ForeignKeyConstraint(['target_instance_id'], ['forgerange.target_instances.id'], ondelete='CASCADE', name='fk_exp_assign_target_instance'),
        PrimaryKeyConstraint('id', name='experience_assignments_pkey'),
        Index('idx_exp_assign_experience', 'experience_id'),
        Index('idx_exp_assign_participant', 'participant_id'),
        Index('idx_exp_assign_target_instance', 'target_instance_id'),
        {'schema': 'forgerange'}
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, server_default=text('gen_random_uuid()'))
    experience_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    participant_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    target_instance_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    permission: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'owner'::text"))
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))

    experience: Mapped['Experiences'] = relationship('Experiences', back_populates='experience_assignments')
    participant: Mapped['Participants'] = relationship('Participants', back_populates='experience_assignments')
    target_instance: Mapped['TargetInstances'] = relationship('TargetInstances', back_populates='experience_assignments')
    evidence_records: Mapped[list['EvidenceRecords']] = relationship('EvidenceRecords', back_populates='experience_assignment')


class NetworkBridges(Base):
    __tablename__ = 'network_bridges'
    __table_args__ = (
        CheckConstraint("state = ANY (ARRAY['available'::text, 'allocated'::text])", name='network_bridges_state_check'),
        ForeignKeyConstraint(['allocated_session_id'], ['forgerange.experience_sessions.id'], name='network_bridges_allocated_session_id_fkey'),
        ForeignKeyConstraint(['proxmox_node_id'], ['forgerange.proxmox_nodes.id'], name='network_bridges_proxmox_node_id_fkey'),
        PrimaryKeyConstraint('id', name='network_bridges_pkey'),
        {'schema': 'forgerange'}
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, server_default=text('gen_random_uuid()'))
    proxmox_node_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    state: Mapped[str] = mapped_column(Text, nullable=False)
    allocated_session_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)

    allocated_session: Mapped[Optional['ExperienceSessions']] = relationship('ExperienceSessions', back_populates='network_bridges')
    proxmox_node: Mapped['ProxmoxNodes'] = relationship('ProxmoxNodes', back_populates='network_bridges')


class SessionVmAllocations(Base):
    __tablename__ = 'session_vm_allocations'
    __table_args__ = (
        CheckConstraint("provision_state = ANY (ARRAY['planned'::text, 'cloning'::text, 'configured'::text, 'starting'::text, 'running'::text, 'stopping'::text, 'stopped'::text, 'destroyed'::text, 'error'::text])", name='session_vm_allocations_provision_state_check'),
        CheckConstraint("role = ANY (ARRAY['participant'::text, 'target'::text, 'sensor'::text])", name='session_vm_allocations_role_check'),
        ForeignKeyConstraint(['proxmox_vm_id'], ['forgerange.proxmox_vms.id'], ondelete='RESTRICT', name='session_vm_allocations_proxmox_vm_id_fkey'),
        ForeignKeyConstraint(['session_id'], ['forgerange.experience_sessions.id'], ondelete='CASCADE', name='session_vm_allocations_session_id_fkey'),
        PrimaryKeyConstraint('id', name='session_vm_allocations_pkey'),
        Index('idx_session_vm_allocations_proxmox_vm', 'proxmox_vm_id'),
        Index('idx_session_vm_allocations_role', 'role'),
        Index('idx_session_vm_allocations_session', 'session_id'),
        Index('uq_session_vm_allocations_session_role_ip', 'session_id', 'role', 'assigned_ip', unique=True),
        {'schema': 'forgerange'}
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, server_default=text('gen_random_uuid()'))
    session_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    proxmox_vm_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    role: Mapped[str] = mapped_column(Text, nullable=False)
    template_name: Mapped[str] = mapped_column(Text, nullable=False)
    bridge_name: Mapped[str] = mapped_column(Text, nullable=False)
    provision_state: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    updated_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    assigned_ip: Mapped[Optional[Any]] = mapped_column(INET)
    hostname: Mapped[Optional[str]] = mapped_column(Text)

    proxmox_vm: Mapped['ProxmoxVms'] = relationship('ProxmoxVms', back_populates='session_vm_allocations')
    session: Mapped['ExperienceSessions'] = relationship('ExperienceSessions', back_populates='session_vm_allocations')


class EvidenceRecords(Base):
    __tablename__ = 'evidence_records'
    __table_args__ = (
        CheckConstraint("jsonb_typeof(raw_statement) = 'object'::text", name='evidence_records_no_mutation'),
        ForeignKeyConstraint(['experience_assignment_id'], ['forgerange.experience_assignments.id'], ondelete='SET NULL', name='evidence_records_experience_assignment_id_fkey'),
        ForeignKeyConstraint(['experience_id'], ['forgerange.experiences.id'], ondelete='CASCADE', name='evidence_records_experience_id_fkey'),
        ForeignKeyConstraint(['participant_id'], ['forgerange.participants.id'], ondelete='CASCADE', name='evidence_records_participant_id_fkey'),
        ForeignKeyConstraint(['sensor_id'], ['forgerange.sensors.id'], ondelete='SET NULL', name='evidence_records_sensor_fk'),
        ForeignKeyConstraint(['target_instance_id'], ['forgerange.target_instances.id'], ondelete='SET NULL', name='evidence_records_target_instance_id_fkey'),
        PrimaryKeyConstraint('id', name='evidence_records_pkey'),
        Index('ix_evidence_records_experience', 'experience_id'),
        Index('ix_evidence_records_participant', 'participant_id'),
        Index('ix_evidence_records_target_instance', 'target_instance_id'),
        Index('ix_evidence_records_time', 'statement_timestamp'),
        Index('ux_evidence_records_lrs_statement', 'lrs_statement_id', unique=True),
        {'schema': 'forgerange'}
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, server_default=text('gen_random_uuid()'))
    participant_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    experience_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    lrs_statement_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    verb_iri: Mapped[str] = mapped_column(Text, nullable=False)
    object_iri: Mapped[str] = mapped_column(Text, nullable=False)
    statement_timestamp: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False)
    lrs_stored_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False)
    received_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    raw_statement: Mapped[dict] = mapped_column(JSONB, nullable=False)
    source: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'forgerange'::text"))
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    target_instance_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    experience_assignment_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    sensor_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)

    experience_assignment: Mapped[Optional['ExperienceAssignments']] = relationship('ExperienceAssignments', back_populates='evidence_records')
    experience: Mapped['Experiences'] = relationship('Experiences', back_populates='evidence_records')
    participant: Mapped['Participants'] = relationship('Participants', back_populates='evidence_records')
    sensor: Mapped[Optional['Sensors']] = relationship('Sensors', back_populates='evidence_records')
    target_instance: Mapped[Optional['TargetInstances']] = relationship('TargetInstances', back_populates='evidence_records')
    anchor_award_proposals: Mapped[list['AnchorAwardProposals']] = relationship('AnchorAwardProposals', back_populates='evidence_record')
    anchor_awards: Mapped[list['AnchorAwards']] = relationship('AnchorAwards', back_populates='evidence_record')


class AnchorAwardProposals(Base):
    __tablename__ = 'anchor_award_proposals'
    __table_args__ = (
        ForeignKeyConstraint(['evidence_record_id'], ['forgerange.evidence_records.id'], ondelete='CASCADE', name='anchor_award_proposals_evidence_record_id_fkey'),
        ForeignKeyConstraint(['participant_id'], ['forgerange.participants.id'], ondelete='CASCADE', name='anchor_award_proposals_participant_id_fkey'),
        PrimaryKeyConstraint('id', name='anchor_award_proposals_pkey'),
        {'schema': 'forgerange'}
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, server_default=text('gen_random_uuid()'))
    evidence_record_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    participant_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    candidate_anchor_ids: Mapped[list[uuid.UUID]] = mapped_column(ARRAY(Uuid()), nullable=False)
    resolution: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    resolved_anchor_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)

    evidence_record: Mapped['EvidenceRecords'] = relationship('EvidenceRecords', back_populates='anchor_award_proposals')
    participant: Mapped['Participants'] = relationship('Participants', back_populates='anchor_award_proposals')


class AnchorAwards(Base):
    __tablename__ = 'anchor_awards'
    __table_args__ = (
        ForeignKeyConstraint(['anchor_id'], ['forgerange.anchors.id'], ondelete='CASCADE', name='anchor_awards_anchor_id_fkey'),
        ForeignKeyConstraint(['evidence_record_id'], ['forgerange.evidence_records.id'], ondelete='SET NULL', name='anchor_awards_evidence_record_id_fkey'),
        ForeignKeyConstraint(['participant_id'], ['forgerange.participants.id'], ondelete='CASCADE', name='anchor_awards_participant_id_fkey'),
        PrimaryKeyConstraint('id', name='anchor_awards_pkey'),
        UniqueConstraint('anchor_id', 'participant_id', name='anchor_awards_anchor_id_participant_id_key'),
        Index('ix_anchor_awards_anchor', 'anchor_id'),
        Index('ix_anchor_awards_awarded_at', 'awarded_at'),
        Index('ix_anchor_awards_participant', 'participant_id'),
        {'schema': 'forgerange'}
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, server_default=text('gen_random_uuid()'))
    anchor_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    participant_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    awarded_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, server_default=text('now()'))
    evidence_record_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid)
    notes: Mapped[Optional[str]] = mapped_column(Text)
    context_json: Mapped[Optional[dict]] = mapped_column(JSONB)

    anchor: Mapped['Anchors'] = relationship('Anchors', back_populates='anchor_awards')
    evidence_record: Mapped[Optional['EvidenceRecords']] = relationship('EvidenceRecords', back_populates='anchor_awards')
    participant: Mapped['Participants'] = relationship('Participants', back_populates='anchor_awards')
