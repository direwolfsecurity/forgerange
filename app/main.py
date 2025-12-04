from fastapi import Depends, FastAPI
from sqlalchemy import text
from fastapi.middleware.cors import CORSMiddleware
from app.db import get_db
from fastapi.staticfiles import StaticFiles

# ----------------------------------------
# ROUTES — only the active ones
# ----------------------------------------
from app.routes import auth
from app.routes import users
from app.routes import teams
from app.routes import anchors as anchor_routes
from app.routes import event
from app.routes import target as target_routes
from app.routes import proxmox
from app.routes import organizations
from app.routes import team_roles
from app.routes import team_members

app = FastAPI(title="ForgeRange Backend", version="2.2")

# ----------------------------------------
# CORS (CRITICAL FOR COOKIE AUTH)
# ----------------------------------------
origins = [
    "http://192.168.100.202:3000",
    "http://localhost:3000",
    "http://127.0.0.1:3000",
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# -------------------------------------------------------------------
# DATABASE MODEL CREATION (DEV MODE ONLY)
# Automatically creates missing tables; does NOT modify existing ones.
# -------------------------------------------------------------------
from app.db import engine
from app.models import Base

@app.on_event("startup")
def create_tables():
    print("🔧 Running SQLAlchemy create_all() — creating any missing tables...")
    Base.metadata.create_all(bind=engine)

# ---------------------------------------
# TEAM LOGO STATIC FILES
# ---------------------------------------
app.mount(
    "/uploads",
    StaticFiles(directory="/opt/forgerange/uploads"),
    name="uploads",
)

# ----------------------------------------
# ROUTER MOUNT POINTS
# ----------------------------------------
app.include_router(auth.router, tags=["Auth"])
app.include_router(users.router, tags=["Users"])
app.include_router(teams.router, tags=["Teams"])
app.include_router(anchor_routes.router, tags=["Anchors"])
app.include_router(event.router, tags=["Events"])
app.include_router(target_routes.router, tags=["Targets"])
app.include_router(proxmox.router, tags=["Proxmox"])
app.include_router(organizations.router, tags=["Organizations"])
app.include_router(team_roles.router, tags=["Team Roles"])
app.include_router(team_members.router, tags=["Team Members"])


# ----------------------------------------
# HEALTH
# ----------------------------------------
@app.get("/")
def root():
    return {"status": "ForgeRange backend online"}

@app.get("/health", tags=["System"])
def health_check(db=Depends(get_db)):
    try:
        db.execute(text("SELECT 1"))
        return {"status": "ok", "db": "reachable"}
    except Exception as e:
        return {"status": "degraded", "db_error": str(e)}

