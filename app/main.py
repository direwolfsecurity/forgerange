#/ app/main.py

from fastapi import Depends, FastAPI
from sqlalchemy import text
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.db import get_db
from fastapi.staticfiles import StaticFiles
from app.routes import experiences_admin

# ----------------------------------------
# ROUTES — only the active ones
# ----------------------------------------
from app.routes import auth
from app.routes import users
from app.routes import teams
from app.routes import event
from app.routes import event_teams
from app.routes import targets
from app.routes import proxmox
from app.routes import infrastructure
from app.routes import organizations
from app.routes import team_roles
from app.routes import team_members
from app.routes import dictionaries
# Ensure model modules import so SQLAlchemy registers them
from app.models import Experience, Participant, ExperienceParticipant, TargetInstance, ExperienceAssignment, Dimension
from app.routes import experiences, participants, experience_assignments
from app.routes import experience_participants
from app.routes import target_templates, target_instances
from app.routes import provision
from app.routes.sessions import router as sessions_router
from app.routes.console_proxy import router as console_proxy_router
from app.routes.evidence import router as evidence_router
from app.routes.anchor_awards import router as anchor_awards_router
from app.routes.anchor_definitions import router as anchor_definitions_router
from app.routes.anchors_read import router as anchors_read_router
from app.routes.play_anchors import router as play_anchors_router
from app.routes.read import anchors as read_anchors
from app.routes.read import anchor_proposals as read_anchor_proposals
from app.routes.read import session_completion as read_session_completion
from app.routes.read import skills as read_skills
from app.routes.read.experience_validation_routes import router as experience_validation_router
from app.routes.experience_lifecycle import router as experiences_lifecycle_router
from app.routes.authoring_frameworks import router as authoring_frameworks_router
from app.routes.read import frameworks as read_frameworks
from app.routes.anchor_rules import router as anchor_rules_router
from app.routes.anchor_context_requirements import router as anchor_context_requirements_router
from app.routes.read import sensors
from app.routes.sensors import router as sensors_write_router
from app.routes.read.dimensions import router as read_dimensions_router
from app.routes.range_assets import router as range_assets_router
from app.routes.range_status import router as range_status_router
from app.routes.range_tools import router as range_tools_router
from app.routes.checker import router as checker_router
from app.routes.classes import router as classes_router
from app.routes.framework_catalogs import router as framework_catalogs_router
from app.routes.learn import router as learn_router
from app.routes.learn_pcap import router as learn_pcap_router
from app.routes.learn_netmap import router as learn_netmap_router
from app.routes.learn_packets import router as learn_packets_router
from app.routes.practice import router as practice_router
from app.routes.practice_servers import router as practice_servers_router
from app.routes.team_proxmox import router as team_proxmox_router
from app.routes.staff_servers import router as staff_servers_router
from app.routes.getting_started import router as getting_started_router
from app.routes.team_server_setup import router as team_server_setup_router
from app.routes.core_build import router as core_build_router
from app.routes.operations import router as operations_router
from app.routes.team_equipment import router as team_equipment_router
from app.routes.self_register import router as self_register_router
from app.routes.defense import public_router as defense_public_router, router as defense_router
from app.routes.economy import router as economy_router
from app.routes.greyctl import router as greyctl_router
from app.routes.defense_play import router as defense_play_router
from app.routes.defense_timeline import router as defense_timeline_router
from app.routes.objectives import router as objectives_router
from app.routes.flag_helper import router as flag_helper_router
from app.routes.proxmox_signin import router as proxmox_signin_router
from app.routes.me import router as me_router
from app.routes.phone_code import router as phone_code_router
from app.routes.roster import router as roster_router
from app.routes.paths import router as paths_router




app = FastAPI(title="ForgeRange Backend", version="2.2")
app.include_router(experiences_admin.router)
app.include_router(anchor_rules_router)
app.include_router(sensors.router)
app.include_router(sensors_write_router)
app.include_router(read_dimensions_router)

# ----------------------------------------
# CORS (CRITICAL FOR COOKIE AUTH)
# ----------------------------------------
origins = settings.CORS_ORIGINS  # FORGERANGE_CORS_ORIGINS

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# -------------------------------------------------------------------
# DATABASE SCHEMA
# The app does NOT author schema. The live PostgreSQL DB is authoritative;
# db/schema.sql is the committed source of truth. See CLAUDE.md → Database.
# -------------------------------------------------------------------

# ---------------------------------------
# TEAM LOGO STATIC FILES
# ---------------------------------------
app.mount(
    "/uploads",
    StaticFiles(directory=settings.UPLOAD_DIR),
    name="uploads",
)

# ----------------------------------------
# ROUTER MOUNT POINTS
# ----------------------------------------
app.include_router(auth.router)
app.include_router(users.router, tags=["Users"])
app.include_router(teams.router, tags=["Teams"])
app.include_router(event.router, tags=["Events"])
app.include_router(event_teams.router)
app.include_router(targets.router, tags=["Targets"])
app.include_router(proxmox.router, tags=["Proxmox"])
app.include_router(infrastructure.router)
app.include_router(organizations.router, tags=["Organizations"])
app.include_router(team_roles.router, tags=["Team Roles"])
app.include_router(team_members.router, tags=["Team Members"])
app.include_router(dictionaries.router, tags=["Dictionaries"])
app.include_router(experiences.router)
app.include_router(participants.router)
app.include_router(experience_assignments.router)
app.include_router(experience_participants.router)
app.include_router(target_templates.router)
app.include_router(target_instances.router)
app.include_router(provision.router)
app.include_router(sessions_router)
app.include_router(console_proxy_router)
app.include_router(evidence_router)
app.include_router(anchor_awards_router)
app.include_router(anchor_definitions_router)
app.include_router(anchor_context_requirements_router)
app.include_router(anchors_read_router)
app.include_router(play_anchors_router)
app.include_router(read_anchors.router)
app.include_router(read_anchor_proposals.router)
app.include_router(read_session_completion.router)
app.include_router(read_skills.router)
app.include_router(experience_validation_router)
app.include_router(experiences_lifecycle_router)
app.include_router(authoring_frameworks_router)
app.include_router(read_frameworks.router)
app.include_router(range_assets_router)
app.include_router(range_status_router)
app.include_router(range_tools_router)
app.include_router(checker_router)
app.include_router(classes_router)
app.include_router(framework_catalogs_router)
app.include_router(learn_router)
app.include_router(learn_pcap_router)
app.include_router(learn_netmap_router)
app.include_router(learn_packets_router)
app.include_router(paths_router)
app.include_router(practice_router)
app.include_router(practice_servers_router)
app.include_router(team_proxmox_router)
app.include_router(staff_servers_router)
app.include_router(team_server_setup_router)
app.include_router(getting_started_router)
app.include_router(core_build_router)
app.include_router(operations_router)
app.include_router(team_equipment_router)
app.include_router(self_register_router)
app.include_router(defense_router)
app.include_router(defense_public_router)
app.include_router(economy_router)
app.include_router(greyctl_router)
app.include_router(defense_play_router)
app.include_router(defense_timeline_router)
app.include_router(objectives_router)
app.include_router(flag_helper_router)
app.include_router(proxmox_signin_router)
app.include_router(me_router)
app.include_router(phone_code_router)
app.include_router(roster_router)

# ----------------------------------------
# HEALTH
# ----------------------------------------
@app.get("/")
def root():
    return {"status": "ForgeRange backend online"}

@app.get("/api/version", tags=["System"])
def version():
    """Which code this server runs (version, git commit, when it started).
    No login: the footer shows it on the sign-in page too. Nothing secret."""
    from app.services.version import version_info

    return version_info()


@app.get("/health", tags=["System"])
def health_check(db=Depends(get_db)):
    try:
        db.execute(text("SELECT 1"))
        return {"status": "ok", "db": "reachable"}
    except Exception as e:
        return {"status": "degraded", "db_error": str(e)}

