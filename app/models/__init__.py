from .base import Base

# Enums
from .enums import RoleType, EventPhase

# People domain
from .organization import Organization
from .team import Team
from .team_role import TeamRole
from .team_member import TeamMember
from .user import User

# Target system (must come BEFORE Event)
from .target import Target
from .industry import Industry
from .service import Service
from .cve import CVE
from .target_industry import TargetIndustry
from .target_service import TargetService
from .target_cve import TargetCVE
#from .target_scoring import TargetScoring
#from .target_mitre import TargetMITRE

from .ics_metadata import ICSTargetMetadata
from .proxmox_target_metadata import ProxmoxTargetMetadata

# Range domain (Event depends on Target)
from .event import Event
from .anchor import Anchor
from .events_log import EventsLog

# Scoring & telemetry
from .capture import Capture

#Frameworks
from .framework import Framework

# Skills catalog (must come before AnchorContextRequirement, which FKs it)
from .skill import Skill

# LRS / xAPI
from .lrs_connection import LrsConnection
from .xapi_profile import XapiProfile
from .xapi_activity import XapiActivity
from .xapi_extension import XapiExtension
from .xapi_verb import XapiVerb

# Infra
from .proxmox_node import ProxmoxNode
from .evidence_record import EvidenceRecord

# NEW: Experience architecture
from .experience import Experience
from .participant import Participant
from .experience_participant import ExperienceParticipant
from .target_instance import TargetInstance
from .experience_assignment import ExperienceAssignment
# app/models/__init__.py
from .experience_lifecycle_transition import ExperienceLifecycleTransition
from .experience_framework import ExperienceFramework
from .dimension import Dimension
from .sensor import Sensor
from .experience_required_sensor import ExperienceRequiredSensor
from .sensor_dimension_support import SensorDimensionSupport

from .anchor_rule import AnchorRule
from .anchor_context_requirement import AnchorContextRequirement
from .anchor_award import AnchorAward
from .anchor_award_proposal import AnchorAwardProposal  # noqa: F401
from .anchor_claim import AnchorClaim  # noqa: F401
from .session_anchor_flag import SessionAnchorFlag  # noqa: F401
from .skills_progress_state import SkillProgressState

# Event <-> Team enrollment (depends on Event + Team, imported above)
from .event_team import EventTeam

# Range asset inventory (standalone, no relationships)
from .range_asset import RangeAsset  # noqa: F401
from .team_asset import TeamAsset  # noqa: F401
from .self_register import AssetService, EnrollmentCode, TeamMarker  # noqa: F401
from .school_class import SchoolClass, ClassMember  # noqa: F401
from .framework_catalog import FrameworkItem, FrameworkLink, FrameworkSync  # noqa: F401
from .learn import ContentPack, ContentPackFramework, LearnAttempt, LearnSource  # noqa: F401
from .path import ContentPath, PathSignoff, PathTaskTick, PathTeamState  # noqa: F401
from .defense import (  # noqa: F401
    EventAdjustment, EventBeaconPing, EventDefense, EventIncidentReport, EventInject, EventInjectAnswer,
    EventFinalMember, EventFinalTeam, EventRedAgent, EventRedFinding, EventRoundResult, EventSensorAlert,
)
from .objective import BoxKey, EventFlagAlert, EventObjective, EventObjectiveFlag, EventSubmission, FlagHelper  # noqa: F401
from .proxmox_signin import ProxmoxSignin, ProxmoxSigninCode  # noqa: F401
from .user_phone_code import UserPhoneCode  # noqa: F401
from .practice import LearningStatement, PracticeBackupServer, PracticeRun  # noqa: F401
from .solve_profile import SolveProfile  # noqa: F401
from .admin_event import AdminEvent  # noqa: F401
from .economy import EconomyResource  # noqa: F401



__all__ = [
    "Base",
    "RoleType",
    "EventPhase",
    "Organization",
    "Team",
    "TeamRole",
    "TeamMember",
    "User",
    "Event",
    "Target",
    "Anchor",
    "EventsLog",
    "Capture",
    "LrsConnection",
    "XapiProfile",
    "XapiActivity",
    "XapiExtension",
    "XapiVerb",
    "ProxmoxNode",
    # New:
    "Experience",
    "Participant",
    "ExperienceParticipant",
    "TargetInstance",
    "ExperienceAssignment",
    "Dimension",
]
