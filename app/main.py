from fastapi import Depends, FastAPI
from sqlalchemy import text
from fastapi.middleware.cors import CORSMiddleware
from app.db import get_db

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

app = FastAPI(title="ForgeRange Backend", version="2.2")

# ----------------------------------------
# CORS (CRITICAL FOR COOKIE AUTH)
# ----------------------------------------
origins = [
    "http://192.168.100.202:5173",
    "http://localhost:5173",
    "http://127.0.0.1:5173",
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ----------------------------------------
# ROUTER MOUNT POINTS
# ----------------------------------------

# Auth (login, logout, /me)
app.include_router(auth.router, prefix="/api/auth", tags=["Auth"])

# Core resources
app.include_router(users.router, prefix="/api/users", tags=["Users"])
app.include_router(teams.router, prefix="/api/teams", tags=["Teams"])
app.include_router(anchor_routes.router, prefix="/api/anchors", tags=["Anchors"])
app.include_router(event.router, prefix="/api/events", tags=["Events"])
app.include_router(target_routes.router, prefix="/api/targets", tags=["Targets"])
app.include_router(proxmox.router, prefix="/api/proxmox", tags=["Proxmox"])
app.include_router(organizations.router, prefix="/api/orgs", tags=["Organizations"])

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
